from pathlib import Path
import zipfile, json, sqlite3, re
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'source_dataset.zip'
OUT = ROOT / 'output'
OUT.mkdir(exist_ok=True)

CITY_MAP = {
    'bengaluru':'Bengaluru','bangalore':'Bengaluru','blr':'Bengaluru',
    'mumbai':'Mumbai','bombay':'Mumbai',
    'gurugram':'Gurugram','gurgaon':'Gurugram',
    'hyderabad':'Hyderabad','hyd':'Hyderabad'
}

def load_csv(z, name):
    return pd.read_csv(z.open(name))

def parse_ist(value):
    """Z/offset timestamps are UTC-normalized then converted to IST; naive values are IST."""
    s = str(value).strip()
    if re.search(r'(Z|[+-]00:00)$', s):
        return pd.to_datetime(s, utc=True).tz_convert('Asia/Kolkata').tz_localize(None)
    return pd.to_datetime(s).tz_localize(None)

def main():
    with zipfile.ZipFile(DATA) as z:
        raw = load_csv(z, 'orders.csv')
        customers = load_csv(z, 'customers.csv')
        stores = load_csv(z, 'stores.csv')
        riders = load_csv(z, 'riders.csv')
        assignment = load_csv(z, 'experiment_assignment.csv')
        rider_cost = load_csv(z, 'cost_rider_by_hour.csv')
        cost = json.loads(z.read('cost_sheet.json'))

    quality = []
    quality.append(('raw_rows_before_cleaning', len(raw)))
    quality.append(('raw_test_rows_before_deduplication', int(raw.is_test.astype(bool).sum())))
    quality.append(('raw_delivered_rows_before_cleaning', int(raw.status.eq('DELIVERED').sum())))
    quality.append(('raw_refund_rows_before_cleaning', int(raw.status.eq('REFUNDED').sum())))
    quality.append(('raw_cancelled_rows_before_cleaning', int(raw.status.eq('CANCELLED').sum())))
    utc_mask = raw.created_at.astype(str).str.endswith('Z')
    quality.append(('raw_utc_timestamp_rows', int(utc_mask.sum())))
    quality.append(('raw_naive_ist_timestamp_rows', int(len(raw)-utc_mask.sum())))
    exact_dup = raw.duplicated(keep='first')
    quality.append(('exact_duplicate_rows_removed', int(exact_dup.sum())))
    d = raw.loc[~exact_dup].copy()
    # Remaining duplicate order_id groups include cross-system copies and same-source rows differing only by city alias.
    # Retain the app record when both systems exist; otherwise retain the first source row.
    dup_order = d.order_id.duplicated(keep=False)
    duplicate_source_counts = d.loc[dup_order].groupby('order_id').source_system.nunique()
    cross_system_ids = int((duplicate_source_counts > 1).sum())
    same_system_ids = int((duplicate_source_counts == 1).sum())
    d['_source_priority'] = d.source_system.map({'app':0, 'legacy_pos':1}).fillna(2)
    d = d.sort_values(['order_id','_source_priority']).drop_duplicates('order_id', keep='first').drop(columns='_source_priority')
    quality.append(('additional_duplicate_order_rows_removed', int(len(raw)-int(exact_dup.sum())-len(d))))
    quality.append(('all_duplicate_order_rows_removed', int(len(raw)-len(d))))
    quality.append(('rows_after_deduplication', int(len(d))))
    quality.append(('cross_system_duplicate_order_ids', int(cross_system_ids)))
    quality.append(('same_system_duplicate_order_ids_with_city_alias_variants', int(same_system_ids)))
    d['city_raw'] = d.city
    d['city'] = d.city.astype(str).str.strip().str.lower().map(CITY_MAP)
    quality.append(('city_alias_rows_normalized_after_deduplication', int((d.city_raw.str.strip()!=d.city).sum())))
    quality.append(('unmapped_city_rows', int(d.city.isna().sum())))
    stamp = d.created_at.astype(str).str.strip()
    utc_mask_d = stamp.str.endswith('Z')
    parsed = pd.Series(index=d.index, dtype='datetime64[ns]')
    parsed.loc[utc_mask_d] = pd.to_datetime(stamp.loc[utc_mask_d], utc=True).dt.tz_convert('Asia/Kolkata').dt.tz_localize(None).values
    parsed.loc[~utc_mask_d] = pd.to_datetime(stamp.loc[~utc_mask_d]).values
    d['created_at_ist'] = parsed
    d['hour'] = d.created_at_ist.dt.hour
    d['order_date'] = d.created_at_ist.dt.normalize()
    d['is_night'] = d.hour.between(0,3)
    d['is_test_raw'] = d.is_test.astype(bool)
    quality.append(('test_rows_after_deduplication', int(d.is_test_raw.sum())))
    quality.append(('test_rows_removed', int(d.is_test_raw.sum())))
    quality.append(('refund_rows_preserved_as_negative_transactions', int(d.status.eq('REFUNDED').sum())))
    quality.append(('non_delivered_rows_excluded', int((d.status!='DELIVERED').sum())))

    # Refund rows are negative GMV and use <order_id>-R. Link to base order ID.
    refunds = d[d.status.eq('REFUNDED')].copy()
    refunds['base_order_id'] = refunds.order_id.str.replace(r'-R$','',regex=True)
    refund_by_order = refunds.groupby('base_order_id').gmv.sum().abs().rename('refunded_gmv')
    delivered = d[d.status.eq('DELIVERED') & ~d.is_test_raw & d.city.notna()].copy()
    quality.append(('cleaned_delivered_orders_after_all_fixes', int(len(delivered))))
    delivered = delivered.merge(refund_by_order, left_on='order_id', right_index=True, how='left')
    delivered['refunded_gmv'] = delivered.refunded_gmv.fillna(0)
    delivered['net_gmv'] = delivered.gmv - delivered.refunded_gmv
    delivered = delivered.merge(stores[['store_id','night_enabled']], on='store_id', how='left')
    delivered = delivered.merge(rider_cost, left_on='hour', right_on='hour', how='left')
    delivered['rider_cost_per_order'] = delivered.rider_cost_per_order.fillna(0)
    delivered['packaging_cost'] = cost['packaging_cost_per_order']
    delivered['net_revenue'] = (delivered.gmv - delivered.discount) * cost['gross_margin_on_goods'] + delivered.delivery_fee
    delivered['is_since_launch'] = delivered.created_at_ist >= pd.Timestamp('2026-09-28 00:00:00')
    post = delivered[delivered.is_since_launch].copy()

    # Store fixed cost: every night from launch through last observed order date, for every night-enabled store,
    # including store-nights with zero delivered orders.
    launch_date = pd.Timestamp('2026-09-28').date()
    last_date = post.created_at_ist.max().date() if len(post) else launch_date
    calendar_nights = (last_date - launch_date).days + 1
    stores['city'] = stores.city.map(CITY_MAP).fillna(stores.city)
    enabled = stores[stores.night_enabled.astype(bool)]
    store_cost_city = enabled.groupby('city').size().mul(calendar_nights * cost['night_store_cost_per_store_per_night_inr'])
    # Allocate costs over observed store-nights with orders for order-level detail; city/night totals below
    # additionally include empty store-nights in total fixed cost.
    night_orders = post[post.is_night]
    counts = night_orders.groupby(['store_id','order_date']).order_id.transform('count')
    post['store_cost_allocated'] = 0.0
    mask = post.is_night & post.night_enabled.fillna(False)
    counts_all = night_orders.groupby(['store_id','order_date']).order_id.transform('count')
    alloc = (cost['night_store_cost_per_store_per_night_inr'] / counts_all)
    post.loc[night_orders.index, 'store_cost_allocated'] = np.where(night_orders.night_enabled.fillna(False), alloc, 0.0)
    post['contribution_before_empty_store_nights'] = post.net_revenue - post.rider_cost_per_order - post.packaging_cost - post.store_cost_allocated
    post['hour_band'] = pd.cut(post.hour, bins=[-1,3,5,11,17,23], labels=['Night (00-03)','Early morning (04-05)','Morning (06-11)','Afternoon (12-17)','Evening (18-23)'])

    # Business questions
    answers=[]
    def add(q, answer, query): answers.append({'question':q,'answer':answer,'query':query})
    add(1, f"{len(delivered):,}", "SELECT COUNT(*) FROM cleaned_orders WHERE status='DELIVERED';")
    # Net GMV by city includes all delivered orders since launch minus linked refunds.
    city_gmv = post.groupby('city').agg(gmv=('gmv','sum'),refunded_gmv=('refunded_gmv','sum')).assign(net_gmv=lambda x:x.gmv-x.refunded_gmv).sort_values('net_gmv',ascending=False)
    add(2, '; '.join(f"{c}: ₹{v:,.2f}" for c,v in city_gmv.net_gmv.items()), "SELECT city, SUM(gmv)-SUM(refunded_gmv) net_gmv FROM post_launch_delivered GROUP BY city ORDER BY net_gmv DESC;")
    add(3, f"{post.is_night.mean()*100:.2f}% ({int(post.is_night.sum()):,}/{len(post):,})", "SELECT 100.0*SUM(is_night)/COUNT(*) FROM post_launch_delivered;")
    aov = post.groupby('is_night').gmv.mean()
    add(4, f"Night ₹{aov.get(True,float('nan')):,.2f}; Day ₹{aov.get(False,float('nan')):,.2f}", "SELECT is_night, AVG(gmv) FROM post_launch_delivered GROUP BY is_night;")
    ontime = post.assign(on_time=post.delivered_minutes.le(post.promised_minutes)).groupby('is_night').on_time.mean()*100
    add(5, f"Night {ontime.get(True,float('nan')):.2f}%; Day {ontime.get(False,float('nan')):.2f}%", "SELECT is_night, 100.0*AVG(CASE WHEN delivered_minutes<=promised_minutes THEN 1.0 ELSE 0 END) FROM post_launch_delivered GROUP BY is_night;")
    # Include zero-order store-nights in total city fixed costs; day store fixed cost is zero.
    margin_rows=[]
    for band, grp in post.groupby('is_night'):
        fixed = float(store_cost_city.sum()) if band else 0.0
        total = grp.net_revenue.sum()-grp.rider_cost_per_order.sum()-grp.packaging_cost.sum()-fixed
        margin_rows.append((bool(band), total/len(grp), total, len(grp), fixed))
    margin_text='; '.join(f"{'Night' if b else 'Day'} ₹{m:,.2f}/order (total contribution ₹{t:,.2f}; fixed night store cost ₹{f:,.2f})" for b,m,t,n,f in margin_rows)
    q6sql = "WITH launch_nights AS (SELECT CAST(julianday(MAX(DATE(created_at_ist)))-julianday('2026-09-28')+1 AS INTEGER) AS n_nights FROM post_launch_delivered), city_fixed AS (SELECT city, COUNT(*) * (SELECT n_nights FROM launch_nights) * 2300.0 AS fixed_cost FROM stores WHERE night_enabled=1 GROUP BY city) SELECT is_night, (SUM(net_revenue)-SUM(rider_cost_per_order)-SUM(packaging_cost)-CASE WHEN is_night=1 THEN (SELECT SUM(fixed_cost) FROM city_fixed) ELSE 0 END)/COUNT(*) AS cm_per_order FROM post_launch_delivered GROUP BY is_night;"
    add(6, margin_text, q6sql)
    city_night=[]
    for city, grp in post[post.is_night].groupby('city'):
        fixed=float(store_cost_city.get(city,0))
        total=grp.net_revenue.sum()-grp.rider_cost_per_order.sum()-grp.packaging_cost.sum()-fixed
        city_night.append((city,total/len(grp),len(grp)))
    city_night.sort(key=lambda x:x[1])
    q7sql = "WITH launch_nights AS (SELECT CAST(julianday(MAX(DATE(created_at_ist)))-julianday('2026-09-28')+1 AS INTEGER) AS n_nights FROM post_launch_delivered), city_fixed AS (SELECT s.city, COUNT(*) * (SELECT n_nights FROM launch_nights) * 2300.0 AS fixed_cost FROM stores s WHERE s.night_enabled=1 GROUP BY s.city) SELECT o.city, (SUM(o.net_revenue)-SUM(o.rider_cost_per_order)-SUM(o.packaging_cost)-MAX(c.fixed_cost))/COUNT(*) AS cm_per_night_order FROM post_launch_delivered o JOIN city_fixed c ON c.city=o.city WHERE o.is_night=1 GROUP BY o.city ORDER BY cm_per_night_order ASC LIMIT 1;"
    add(7, f"{city_night[0][0]} (₹{city_night[0][1]:,.2f}/night order)", q7sql)
    night_counts=post[post.is_night].groupby('customer_id').size()
    repeat=(night_counts.ge(2).mean()*100) if len(night_counts) else 0
    add(8, f"{repeat:.2f}% ({int(night_counts.ge(2).sum()):,}/{len(night_counts):,} customers)", "SELECT 100.0*AVG(CASE WHEN night_orders>=2 THEN 1.0 ELSE 0 END) FROM (SELECT customer_id, COUNT(*) night_orders FROM post_launch_delivered WHERE is_night=1 GROUP BY customer_id);")
    refund_rate=post.groupby('is_night').refunded_gmv.sum()/post.groupby('is_night').gmv.sum()*100
    add(9, f"Night {refund_rate.get(True,0):.2f}%; Day {refund_rate.get(False,0):.2f}%", "SELECT is_night, 100.0*SUM(refunded_gmv)/SUM(gmv) FROM post_launch_delivered GROUP BY is_night;")
    add(10, f"{len(raw)-len(d):,} total duplicate order rows removed ({int(exact_dup.sum()):,} exact duplicate rows plus {len(raw)-int(exact_dup.sum())-len(d):,} duplicate order-id copies)", "SELECT COUNT(*)-COUNT(DISTINCT order_id) AS duplicate_order_rows FROM raw_orders;")
    add(11, f"{int(utc_mask.sum()):,}", "SELECT COUNT(*) FROM raw_orders WHERE created_at LIKE '%Z';")

    # Experiment: assigned population is denominator, not only purchasers.
    # Build customer-level outcomes so all assigned users, including zero-order users, remain in the analysis.
    exp = assignment.merge(customers[['customer_id','city']],on='customer_id',how='left')
    exp['city'] = exp.city.map(CITY_MAP).fillna(exp.city)
    exp['experiment_group'] = exp.experiment_group.astype(str)
    night_post = post[post.is_night].copy()
    night_agg = night_post.groupby('customer_id').agg(night_orders=('order_id','count'), night_gmv=('gmv','sum'), night_net_revenue=('net_revenue','sum'), night_rider=('rider_cost_per_order','sum'), night_packaging=('packaging_cost','sum'))
    all_post_agg = post.groupby('customer_id').agg(all_orders=('order_id','count'), all_gmv=('gmv','sum'), all_discount=('discount','sum'))
    exp = exp.merge(night_agg,on='customer_id',how='left').merge(all_post_agg,on='customer_id',how='left')
    for c in ['night_orders','night_gmv','night_net_revenue','night_rider','night_packaging','all_orders','all_gmv','all_discount']:
        exp[c] = exp[c].fillna(0)
    exp['night_conversion'] = (exp.night_orders>0).astype(int)
    exp['night_frequency'] = exp.night_orders
    exp['night_aov'] = np.where(exp.night_orders>0, exp.night_gmv/exp.night_orders, np.nan)
    exp['night_margin_total_pre_store'] = exp.night_net_revenue-exp.night_rider-exp.night_packaging
    # Allocate the entire city-level fixed night-store burden across that city's night orders.
    city_night_counts = night_post.groupby('city').order_id.count()
    city_cost_per_night_order = (store_cost_city / city_night_counts).replace([np.inf, -np.inf], 0).fillna(0)
    user_city_nights = night_post.groupby(['customer_id','city']).order_id.count().rename('city_night_orders').reset_index()
    user_city_nights['fixed_store_cost_share'] = user_city_nights.apply(lambda r: r.city_night_orders * float(city_cost_per_night_order.get(r.city,0)), axis=1)
    user_fixed = user_city_nights.groupby('customer_id').fixed_store_cost_share.sum().rename('night_fixed_store_cost_share')
    exp = exp.merge(user_fixed, on='customer_id', how='left')
    exp['night_fixed_store_cost_share'] = exp.night_fixed_store_cost_share.fillna(0)
    exp['night_margin_per_user'] = exp.night_margin_total_pre_store-exp.night_fixed_store_cost_share
    expsum=exp.groupby('experiment_group').agg(assigned_users=('customer_id','nunique'),night_orders=('night_orders','sum'),night_buyers=('night_conversion','sum'),night_gmv=('night_gmv','sum'),night_margin_pre_store=('night_margin_total_pre_store','sum'),mean_night_aov=('night_aov','mean'),mean_night_orders_per_user=('night_frequency','mean'))
    exp_rates=expsum.night_orders/expsum.assigned_users
    lift=(exp_rates.get('free_delivery',0)/exp_rates.get('control',np.nan)-1)*100
    add(12, f"Free delivery {exp_rates.get('free_delivery',0):.4f} night orders/assigned user; Control {exp_rates.get('control',0):.4f}; lift {lift:.2f}%", "SELECT experiment_group, COUNT(DISTINCT customer_id) assigned_users, SUM(night_orders)*1.0/COUNT(DISTINCT customer_id) night_orders_per_user FROM experiment_user_rollup GROUP BY experiment_group;")
    # Welch tests and approximate 95% CIs on user-level outcomes.
    exp_stats=[]
    for metric in ['night_conversion','night_frequency','night_aov','night_margin_per_user']:
        a=exp.loc[exp.experiment_group.eq('free_delivery'),metric].dropna().astype(float)
        b=exp.loc[exp.experiment_group.eq('control'),metric].dropna().astype(float)
        diff=a.mean()-b.mean(); se=np.sqrt(a.var(ddof=1)/len(a)+b.var(ddof=1)/len(b))
        ci=(diff-1.96*se,diff+1.96*se)
        p=float(stats.ttest_ind(a,b,equal_var=False,nan_policy='omit').pvalue)
        exp_stats.append({'metric':metric,'free_delivery_mean':a.mean(),'control_mean':b.mean(),'difference':diff,'ci95_low':ci[0],'ci95_high':ci[1],'welch_p_value':p,'n_free':len(a),'n_control':len(b)})
    exp_stats=pd.DataFrame(exp_stats)
    # City allocation balance as a basic randomisation diagnostic.
    city_table=pd.crosstab(exp.city,exp.experiment_group)
    city_balance=city_table.div(city_table.sum(axis=0),axis=1).reset_index()
    city_chi2, city_p, city_dof, city_expected = stats.chi2_contingency(city_table)
    # Pre-launch customer order frequency is another randomisation balance check.
    pre = delivered[~delivered.is_since_launch].groupby('customer_id').size().rename('prelaunch_orders')
    exp = exp.merge(pre, on='customer_id', how='left')
    exp['prelaunch_orders'] = exp.prelaunch_orders.fillna(0)
    bal_a=exp.loc[exp.experiment_group.eq('free_delivery'),'prelaunch_orders']
    bal_b=exp.loc[exp.experiment_group.eq('control'),'prelaunch_orders']
    prelaunch_p=float(stats.ttest_ind(bal_a,bal_b,equal_var=False).pvalue)
    pd.DataFrame([{'check':'city_distribution_chi_square','statistic':city_chi2,'p_value':city_p,'degrees_freedom':city_dof},{'check':'prelaunch_orders_welch_t','statistic':float(stats.ttest_ind(bal_a,bal_b,equal_var=False).statistic),'p_value':prelaunch_p,'degrees_freedom':None}]).to_csv(OUT/'experiment_randomisation_checks.csv',index=False)
    # Weekly trend to inspect novelty / decay (frequency per assigned user per group-week).
    week_orders = post[post.is_night].merge(assignment[['customer_id','experiment_group']],on='customer_id',how='inner')
    week_orders['week'] = week_orders.created_at_ist.dt.to_period('W').astype(str)
    weekly_counts=week_orders.groupby(['week','experiment_group']).size().rename('night_orders').reset_index()
    weekly_users=assignment.assign(week='all').groupby('experiment_group').customer_id.nunique().rename('assigned_users')
    weekly_counts['assigned_users']=weekly_counts.experiment_group.map(weekly_users)
    weekly_counts['night_orders_per_assigned_user']=weekly_counts.night_orders/weekly_counts.assigned_users

    # M2 detailed contribution margin breakdowns by hour band and city.
    band_rows=[]
    for band_name, grp in post.groupby('hour_band', observed=False):
        is_night_band = str(band_name).startswith('Night')
        fixed = float(store_cost_city.sum()) if is_night_band else 0.0
        total = grp.net_revenue.sum()-grp.rider_cost_per_order.sum()-grp.packaging_cost.sum()-fixed
        band_rows.append({'hour_band':str(band_name),'orders':len(grp),'total_contribution':total,'cm_per_order':total/len(grp) if len(grp) else np.nan,'fixed_night_store_cost':fixed})
    city_rows=[]; city_band_rows=[]
    for city_name, grp in post.groupby('city'):
        fixed=float(store_cost_city.get(city_name,0))
        total=grp.net_revenue.sum()-grp.rider_cost_per_order.sum()-grp.packaging_cost.sum()-fixed
        city_rows.append({'city':city_name,'orders':len(grp),'total_contribution':total,'cm_per_order':total/len(grp),'fixed_night_store_cost':fixed})
        for band_name, sub in grp.groupby('hour_band', observed=False):
            fixed_band=fixed if str(band_name).startswith('Night') else 0.0
            total_band=sub.net_revenue.sum()-sub.rider_cost_per_order.sum()-sub.packaging_cost.sum()-fixed_band
            city_band_rows.append({'city':city_name,'hour_band':str(band_name),'orders':len(sub),'total_contribution':total_band,'cm_per_order':total_band/len(sub) if len(sub) else np.nan,'fixed_night_store_cost':fixed_band})
    pd.DataFrame(band_rows).to_csv(OUT/'margin_by_hour_band.csv',index=False)
    pd.DataFrame(city_rows).to_csv(OUT/'margin_by_city.csv',index=False)
    pd.DataFrame(city_band_rows).to_csv(OUT/'margin_by_city_hour_band.csv',index=False)

    # Bonus 1: cross-day behavior of night customers.
    night_customer_ids=set(post.loc[post.is_night,'customer_id'])
    day_behavior=post[~post.is_night].groupby('customer_id').agg(day_orders=('order_id','count'),day_gmv=('gmv','sum'))
    night_customer_day=day_behavior.loc[day_behavior.index.isin(night_customer_ids)]
    bonus_day=pd.DataFrame([{'night_customers':len(night_customer_ids),'night_customers_with_day_orders':len(night_customer_day),'share_night_customers_also_ordering_day_pct':100*len(night_customer_day)/max(1,len(night_customer_ids)),'avg_day_orders_per_night_customer':night_customer_day.day_orders.sum()/max(1,len(night_customer_ids)),'avg_day_orders_among_day_buyers':night_customer_day.day_orders.mean() if len(night_customer_day) else 0}])
    bonus_day.to_csv(OUT/'bonus_night_users_day_behavior.csv',index=False)
    # Bonus 2: transparent linear-trend baseline for next four weeks of night orders.
    weekly_night=post[post.is_night].assign(week_start=lambda x:x.created_at_ist.dt.to_period('W').dt.start_time).groupby('week_start').size().rename('night_orders').reset_index().sort_values('week_start')
    x=np.arange(len(weekly_night),dtype=float); y=weekly_night.night_orders.to_numpy(dtype=float)
    slope,intercept=np.polyfit(x,y,1) if len(y)>=2 else (0.0,float(y.mean()) if len(y) else 0.0)
    forecast=pd.DataFrame({'forecast_week_number':np.arange(len(y),len(y)+4),'forecast_night_orders':[max(0,round(intercept+slope*i)) for i in range(len(y),len(y)+4)]})
    forecast['model']='linear trend on observed weekly night orders; no seasonality / external drivers'
    weekly_night.to_csv(OUT/'bonus_historical_weekly_night_orders.csv',index=False)
    forecast.to_csv(OUT/'bonus_four_week_forecast.csv',index=False)

    # Save cleaned fact tables and answer/quality tables.
    delivered.to_csv(OUT/'cleaned_delivered_orders.csv',index=False)
    post.to_csv(OUT/'post_launch_orders.csv',index=False)
    pd.DataFrame(answers).to_csv(OUT/'12_answers.csv',index=False)
    pd.DataFrame(quality,columns=['metric','rows']).to_csv(OUT/'data_quality_log.csv',index=False)
    city_gmv.reset_index().to_csv(OUT/'net_gmv_by_city.csv',index=False)
    pd.DataFrame(margin_rows,columns=['is_night','cm_per_order','total_contribution','orders','night_store_fixed_cost']).to_csv(OUT/'margin_by_period.csv',index=False)
    exp.to_csv(OUT/'experiment_user_rollup.csv',index=False)
    exp_stats.to_csv(OUT/'experiment_tests.csv',index=False)
    city_balance.to_csv(OUT/'experiment_city_balance.csv',index=False)
    weekly_counts.to_csv(OUT/'experiment_weekly.csv',index=False)
    store_cost_city.rename('fixed_night_store_cost').reset_index().to_csv(OUT/'night_store_cost_by_city.csv',index=False)
    # Store cleaned tables in SQLite for query reproduction.
    con=sqlite3.connect(OUT/'zippto.db')
    raw.to_sql('raw_orders',con,if_exists='replace',index=False)
    delivered.to_sql('cleaned_orders',con,if_exists='replace',index=False)
    stores.to_sql('stores',con,if_exists='replace',index=False)
    post.to_sql('post_launch_delivered',con,if_exists='replace',index=False)
    assignment.to_sql('experiment_assignment',con,if_exists='replace',index=False)
    exp.to_sql('experiment_user_rollup',con,if_exists='replace',index=False)
    con.close()
    print('DATA QUALITY\n',pd.DataFrame(quality,columns=['metric','rows']).to_string(index=False))
    print('\nANSWERS\n',pd.DataFrame(answers).to_string(index=False))
    print('\nCITY MARGIN',city_night)
    print('\nEXPERIMENT\n',expsum.to_string())
    print('\nEXPERIMENT TESTS\n',exp_stats.to_string(index=False))

if __name__=='__main__': main()
