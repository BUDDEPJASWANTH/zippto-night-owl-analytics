from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.express as px

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'output'
st.set_page_config(page_title='Zippto Night Owl | Analytics',page_icon='🌙',layout='wide')
st.title('🌙 Zippto Night Owl')
st.caption('Are late-night orders making or losing money? | Data Analyst Round 2')

@st.cache_data
def read_output(name, **kwargs):
    path=OUT/name
    if not path.exists(): path=OUT/(name+'.gz')
    return pd.read_csv(path, **kwargs)

@st.cache_data
def load():
    d=read_output('post_launch_orders.csv',parse_dates=['created_at_ist','order_date'])
    a=pd.read_csv(OUT/'12_answers.csv')
    q=pd.read_csv(OUT/'data_quality_log.csv')
    e=read_output('experiment_user_rollup.csv')
    weekly=pd.read_csv(OUT/'experiment_weekly.csv')
    tests=pd.read_csv(OUT/'experiment_tests.csv')
    costs=pd.read_csv(OUT/'night_store_cost_by_city.csv')
    balance=pd.read_csv(OUT/'experiment_randomisation_checks.csv')
    margin_band=pd.read_csv(OUT/'margin_by_hour_band.csv')
    margin_city_band=pd.read_csv(OUT/'margin_by_city_hour_band.csv')
    return d,a,q,e,weekly,tests,costs,balance,margin_band,margin_city_band

try:
    d,answers,quality,exp,weekly,tests,costs,balance,margin_band,margin_city_band=load()
except Exception:
    st.error('Analysis outputs are missing. Run `python src/analysis.py` first.')
    st.stop()

cities=sorted(d.city.dropna().unique())
hour_band=d.hour.map(lambda h:'Night (00–03)' if h<4 else 'Early morning (04–05)' if h<6 else 'Morning (06–11)' if h<12 else 'Afternoon (12–17)' if h<18 else 'Evening (18–23)')
d=d.assign(hour_band=hour_band,week=d.created_at_ist.dt.to_period('W').astype(str))
with st.sidebar:
    st.header('Filters')
    city=st.multiselect('City',cities,default=cities)
    bands=sorted(d.hour_band.unique())
    band=st.multiselect('Hour band',bands,default=bands)
    weeks=sorted(d.week.unique())
    selected_weeks=st.multiselect('Week',weeks,default=weeks)
    groups=sorted(exp.experiment_group.dropna().unique())
    group=st.multiselect('Experiment group',groups,default=groups)

f=d[d.city.isin(city)&d.hour_band.isin(band)&d.week.isin(selected_weeks)].copy()
# experiment filter is applied by customer assignment when group is selected
exp_ids=set(exp.loc[exp.experiment_group.isin(group),'customer_id'])
f=f[f.customer_id.isin(exp_ids)]
night=f[f.is_night.astype(bool)]
orders=len(f); gmv=f.gmv.sum(); aov=f.gmv.mean() if orders else 0
on_time=(f.delivered_minutes<=f.promised_minutes).mean()*100 if orders else 0
repeat=(night.groupby('customer_id').size().ge(2).mean()*100) if len(night) else 0
# Fixed store cost is city-level and includes all store-nights, even empty store-nights.
# Charge fixed night-store costs for every calendar night in the selected weeks, including empty store-nights.
selected_dates=set()
for w in selected_weeks:
    period=pd.Period(w, freq='W')
    for day in pd.date_range(period.start_time.normalize(),period.end_time.normalize(),freq='D'):
        if day>=pd.Timestamp('2026-09-28') and day<=d.created_at_ist.max().normalize(): selected_dates.add(day)
fixed_city_total={c: (float(costs.loc[costs.city.eq(c),'fixed_night_store_cost'].sum()) / max(1, d.created_at_ist.max().normalize().dayofyear-pd.Timestamp('2026-09-28').dayofyear+1))*len(selected_dates) for c in city}
base_night_counts=d[d.city.isin(city)&d.week.isin(selected_weeks)&d.is_night.astype(bool)].groupby('city').order_id.count()
selected_night_counts=f[f.is_night.astype(bool)].groupby('city').order_id.count()
fixed=sum(fixed_city_total.get(c,0)*selected_night_counts.get(c,0)/max(1,base_night_counts.get(c,0)) for c in city)
margin_total=(f.net_revenue-f.rider_cost_per_order-f.packaging_cost).sum()-fixed
cm=margin_total/orders if orders else 0

c1,c2,c3,c4,c5,c6=st.columns(6)
c1.metric('Delivered orders',f'{orders:,}')
c2.metric('GMV',f'₹{gmv:,.0f}')
c3.metric('Average order value',f'₹{aov:,.2f}')
c4.metric('Contribution / order',f'₹{cm:,.2f}',help='Fixed night-store costs include enabled store-nights with zero orders for the selected calendar weeks.')
c5.metric('Night repeat rate',f'{repeat:.1f}%')
c6.metric('On-time delivery',f'{on_time:.1f}%')
st.divider()

left,right=st.columns(2)
with left:
    st.subheader('Orders by hour')
    hourly=f.groupby('hour').order_id.count().reindex(range(24),fill_value=0).rename('orders').reset_index()
    st.plotly_chart(px.bar(hourly,x='hour',y='orders',title='Delivered orders by IST hour'),use_container_width=True)
with right:
    st.subheader('Contribution by city')
    city_metrics=[]
    for c,g in f.groupby('city'):
        fixed_city=fixed_city_total.get(c,0)*selected_night_counts.get(c,0)/max(1,base_night_counts.get(c,0))
        total=(g.net_revenue-g.rider_cost_per_order-g.packaging_cost).sum()-fixed_city
        city_metrics.append({'city':c,'margin_per_order':total/len(g) if len(g) else 0})
    cm_df=pd.DataFrame(city_metrics)
    st.plotly_chart(px.bar(cm_df,x='city',y='margin_per_order',title='Contribution margin per order by city'),use_container_width=True)

st.subheader('Contribution margin by hour band and city')
city_band_rows=[]
for (c,b),g in f.groupby(['city','hour_band'],observed=False):
    fixed_city_day=0.0
    if str(b).startswith('Night'):
        city_total=fixed_city_total.get(c,0)
        base_count=base_night_counts.get(c,0)
        fixed_city_day=city_total*int(g.is_night.astype(bool).sum())/max(1,base_count)
    total=(g.net_revenue-g.rider_cost_per_order-g.packaging_cost).sum()-fixed_city_day
    if len(g): city_band_rows.append({'city':c,'hour_band':str(b),'cm_per_order':total/len(g)})
show_city_band=pd.DataFrame(city_band_rows)
if not show_city_band.empty:
    st.plotly_chart(px.bar(show_city_band,x='hour_band',y='cm_per_order',color='city',barmode='group',title='Contribution margin / order by city and IST hour band'),use_container_width=True)

left,right=st.columns(2)
with left:
    st.subheader('Night vs day')
    band_metrics=f.assign(period=f.is_night.map({True:'Night',False:'Day'})).groupby('period').agg(orders=('order_id','count'),gmv=('gmv','sum'),aov=('gmv','mean'),on_time=('delivered_minutes',lambda x: (x<=f.loc[x.index,'promised_minutes']).mean()*100)).reset_index()
    st.dataframe(band_metrics,hide_index=True,use_container_width=True)
with right:
    st.subheader('Weekly demand')
    trend=f.groupby('week').agg(orders=('order_id','count'),gmv=('gmv','sum')).reset_index()
    st.plotly_chart(px.line(trend,x='week',y='orders',markers=True,title='Delivered orders by week'),use_container_width=True)

st.divider()
st.header('Experiment readout')
st.caption('Assigned-user denominator; outcomes include zero-order assigned users. Customer-level margin includes allocated city night-store fixed costs.')
exp_view=exp[exp.experiment_group.isin(group)]
summary=exp_view.groupby('experiment_group').agg(assigned_users=('customer_id','nunique'),night_orders=('night_orders','sum'),night_buyers=('night_conversion','sum'),avg_night_orders_per_user=('night_frequency','mean'),avg_night_aov=('night_aov','mean'),margin_per_assigned_user=('night_margin_per_user','mean')).reset_index()
st.dataframe(summary,hide_index=True,use_container_width=True)
st.subheader('Treatment effect and uncertainty')
st.dataframe(tests,hide_index=True,use_container_width=True)
st.subheader('Weekly treatment / control trend')
st.plotly_chart(px.line(weekly[weekly.experiment_group.isin(group)],x='week',y='night_orders_per_assigned_user',color='experiment_group',markers=True),use_container_width=True)

st.divider()
st.header('Data quality audit')
st.dataframe(quality,hide_index=True,use_container_width=True)
st.header('12 business questions')
st.dataframe(answers[['question','answer']],hide_index=True,use_container_width=True)
with st.expander('Show answer queries'):
    st.dataframe(answers[['question','query']],hide_index=True,use_container_width=True)
