# Zippto Night Owl — Analytics report

## Executive summary

Night delivery is currently **not contribution-margin positive**: −₹21.52 per delivered night order versus +₹97.17 during the day. Night orders represent 16.89% of post-launch delivered orders, and 85.72% of night customers placed at least two night orders. The randomized free-delivery group placed 14.85% more night orders per assigned user, but conversion and AOV did not materially improve; customer-level margin was worse. Recommendation: retain a controlled night pilot, optimize city/store economics and redesign the incentive before expansion.

## Scope and definitions

- Night: 00:00–03:59 IST.
- Since launch: 28 September 2026 00:00 IST onward.
- Analysis population: cleaned delivered orders only; tests, duplicate rows and non-delivered transactions are excluded from delivered-order metrics.
- Refund rows are negative transactions keyed by `<order_id>-R`; linked refunded GMV is used in net GMV and refund-rate calculations.
- Net revenue follows `cost_sheet.json`: `22% × (GMV − discount) + delivery fee`.
- Contribution margin deducts rider cost by IST order hour, ₹7 packaging per order and ₹2,300 per night-enabled store per calendar night. Fixed night store costs include store-nights with no orders.

## Data quality

| Check | Count / result |
|---|---:|
| Raw rows | 340,249 |
| Exact duplicate rows removed | 1,133 |
| Additional duplicate order-ID copies removed | 2,569 (1,547 cross-system IDs; 1,022 same-source IDs with city alias variants) |
| Total duplicate rows removed | 3,702 |
| Rows after deduplication | 336,547 |
| UTC-stamped raw timestamps converted to IST | 102,224 |
| Naive timestamps interpreted as IST | 238,025 |
| City alias / spelling rows normalized | 101,201 |
| Raw test rows / post-dedup test rows removed | 917 / 900 |
| Refund rows preserved as negative transactions after deduplication | 10,005 |
| Non-delivered rows excluded after deduplication | 18,696 |
| Cleaned delivered orders after all fixes | 316,981 |

**Deduplication rule:** exact duplicate rows were removed first. For remaining duplicate `order_id` values, one canonical row was retained, preferring the app record over the legacy POS record. The UTC/IST normalization is important because converting UTC timestamps before classifying the 00:00–04:00 IST window changes which orders count as night orders.

## Unit economics

| Period | Delivered orders | Contribution / order | Total contribution |
|---|---:|---:|---:|
| Day | 144,383 | ₹97.17 | ₹14,030,313.76 |
| Night | 29,343 | −₹21.52 | −₹631,513.43 |

Night fixed store cost in the post-launch period was ₹2,060,800 across all enabled stores and calendar nights, including zero-order store-nights. City night contribution per order: Bengaluru −₹1.77; Mumbai −₹9.41; Gurugram −₹50.65; Hyderabad −₹52.14. Hyderabad is the most negative.

## Experiment

Assignment balance checks found no material imbalance by city (chi-square p=0.492) or pre-launch order frequency (Welch p=0.826). Outcomes use every assigned customer as denominator, including customers with zero post-launch night orders.

| Outcome | Free delivery | Control | Difference (free − control) | 95% CI | Welch p |
|---|---:|---:|---:|---:|---:|
| Night conversion | 21.53% | 21.18% | +0.35 pp | −0.43 to +1.14 pp | 0.377 |
| Night orders / assigned user | 0.7467 | 0.6501 | +0.0966 | +0.0670 to +0.1262 | <0.001 |
| Night AOV | ₹473.89 | ₹474.34 | −₹0.45 | −₹6.45 to +₹5.56 | 0.884 |
| Margin / assigned user | −₹24.59 | −₹5.39 | −₹19.20 | −₹20.51 to −₹17.89 | <0.001 |

Weekly night order frequency in the treatment group was initially higher than control, but the gap narrowed through the eight observed weeks and was approximately zero in the final week. This is consistent with a possible novelty/decay pattern; it should be monitored rather than treated as proof of a novelty effect.

## Bonus analyses

- 86.31% of customers who placed at least one night order also placed at least one day order during the post-launch period.
- A simple linear trend on observed weekly night orders forecasts 3,436; 3,384; 3,332; and 3,281 night orders for the next four weeks. This is a baseline extrapolation only; it has no seasonality, holiday, weather, campaign or capacity features.

## AI judgment

AI assistance was used to scaffold the analysis, generate query templates and review statistical interpretation. The outputs were checked against raw row counts, distinct order IDs, timestamp pairs, city mappings, the cost sheet, SQLite query results and independent aggregate calculations. One early generated approach would have removed only exact duplicate rows and missed 2,569 repeated order-ID rows: 1,547 cross-system IDs and 1,022 same-source IDs whose city values differed only by alias; the final pipeline deduplicates by canonical order ID after exact-row removal. Another important validation was ensuring that fixed store costs were charged for enabled store-nights with zero orders, not only store-nights that had transactions. All assumptions and code paths are documented so they can be explained in the walkthrough.

## Limitations

- The supplied net-revenue formula is followed literally; refunds are included in net GMV/refund metrics but are not separately applied to the contribution formula because the cost sheet does not specify a refund adjustment to net revenue.
- The experiment analysis is at customer level and uses Welch tests with normal-approximation 95% confidence intervals. The treatment group was assigned at customer level; no claim of long-term retention is made.
- The linear forecast is intentionally simple and should not be used for staffing or inventory commitments without further validation.

## Reproducibility

Run `python src/analysis.py`, then `streamlit run app.py`. The generated answer table and SQL database are in `output/`; query templates are in `sql/answers.sql`.

## Contribution margin by hour band and city

| Hour band | Orders | Total contribution | Contribution / order | Fixed night store cost |
|---|---:|---:|---:|---:|
| Night (00-03) | 29,343 | ₹-631,513.43 | ₹-21.52 | ₹2,060,800.00 |
| Early morning (04-05) | 0 | ₹0.00 | — | ₹0.00 |
| Morning (06-11) | 30,545 | ₹2,981,613.32 | ₹97.61 | ₹0.00 |
| Afternoon (12-17) | 49,634 | ₹4,884,796.40 | ₹98.42 | ₹0.00 |
| Evening (18-23) | 64,204 | ₹6,163,904.03 | ₹96.00 | ₹0.00 |

| City | Hour band | Orders | Contribution / order | Fixed night store cost |
|---|---|---:|---:|---:|
| Bengaluru | Night (00-03) | 10,070 | ₹-1.77 | ₹515,200.00 |
| Bengaluru | Early morning (04-05) | 0 | — | ₹0.00 |
| Bengaluru | Morning (06-11) | 10,267 | ₹97.70 | ₹0.00 |
| Bengaluru | Afternoon (12-17) | 16,608 | ₹98.93 | ₹0.00 |
| Bengaluru | Evening (18-23) | 21,804 | ₹95.16 | ₹0.00 |
| Gurugram | Night (00-03) | 5,239 | ₹-50.65 | ₹515,200.00 |
| Gurugram | Early morning (04-05) | 0 | — | ₹0.00 |
| Gurugram | Morning (06-11) | 5,413 | ₹98.12 | ₹0.00 |
| Gurugram | Afternoon (12-17) | 8,958 | ₹98.86 | ₹0.00 |
| Gurugram | Evening (18-23) | 11,399 | ₹96.42 | ₹0.00 |
| Hyderabad | Night (00-03) | 5,061 | ₹-52.14 | ₹515,200.00 |
| Hyderabad | Early morning (04-05) | 0 | — | ₹0.00 |
| Hyderabad | Morning (06-11) | 5,523 | ₹96.94 | ₹0.00 |
| Hyderabad | Afternoon (12-17) | 8,818 | ₹97.84 | ₹0.00 |
| Hyderabad | Evening (18-23) | 11,240 | ₹96.68 | ₹0.00 |
| Mumbai | Night (00-03) | 8,973 | ₹-9.41 | ₹515,200.00 |
| Mumbai | Early morning (04-05) | 0 | — | ₹0.00 |
| Mumbai | Morning (06-11) | 9,342 | ₹97.62 | ₹0.00 |
| Mumbai | Afternoon (12-17) | 15,250 | ₹97.93 | ₹0.00 |
| Mumbai | Evening (18-23) | 19,761 | ₹96.31 | ₹0.00 |

## The 12 business questions — answer and query table

| # | Answer | Query used |
|---:|---|---|
| 1 | 316,981 | `SELECT COUNT(*) FROM cleaned_orders WHERE status='DELIVERED';` |
| 2 | Bengaluru: ₹32,123,771.74; Mumbai: ₹29,164,027.49; Gurugram: ₹17,017,372.66; Hyderabad: ₹16,815,852.52 | `SELECT city, SUM(gmv)-SUM(refunded_gmv) net_gmv FROM post_launch_delivered GROUP BY city ORDER BY net_gmv DESC;` |
| 3 | 16.89% (29,343/173,726) | `SELECT 100.0*SUM(is_night)/COUNT(*) FROM post_launch_delivered;` |
| 4 | Night ₹475.08; Day ₹575.30 | `SELECT is_night, AVG(gmv) FROM post_launch_delivered GROUP BY is_night;` |
| 5 | Night 80.31%; Day 66.58% | `SELECT is_night, 100.0*AVG(CASE WHEN delivered_minutes<=promised_minutes THEN 1.0 ELSE 0 END) FROM post_launch_delivered GROUP BY is_night;` |
| 6 | Day ₹97.17/order (total contribution ₹14,030,313.76; fixed night store cost ₹0.00); Night ₹-21.52/order (total contribution ₹-631,513.43; fixed night store cost ₹2,060,800.00) | `WITH launch_nights AS (SELECT CAST(julianday(MAX(DATE(created_at_ist)))-julianday('2026-09-28')+1 AS INTEGER) AS n_nights FROM post_launch_delivered), city_fixed AS (SELECT city, COUNT(*) * (SELECT n_nights FROM launch_nights) * 2300.0 AS fixed_cost FROM stores WHERE night_enabled=1 GROUP BY city) SELECT is_night, (SUM(net_revenue)-SUM(rider_cost_per_order)-SUM(packaging_cost)-CASE WHEN is_night=1 THEN (SELECT SUM(fixed_cost) FROM city_fixed) ELSE 0 END)/COUNT(*) AS cm_per_order FROM post_launch_delivered GROUP BY is_night;` |
| 7 | Hyderabad (₹-52.14/night order) | `WITH launch_nights AS (SELECT CAST(julianday(MAX(DATE(created_at_ist)))-julianday('2026-09-28')+1 AS INTEGER) AS n_nights FROM post_launch_delivered), city_fixed AS (SELECT s.city, COUNT(*) * (SELECT n_nights FROM launch_nights) * 2300.0 AS fixed_cost FROM stores s WHERE s.night_enabled=1 GROUP BY s.city) SELECT o.city, (SUM(o.net_revenue)-SUM(o.rider_cost_per_order)-SUM(o.packaging_cost)-MAX(c.fixed_cost))/COUNT(*) AS cm_per_night_order FROM post_launch_delivered o JOIN city_fixed c ON c.city=o.city WHERE o.is_night=1 GROUP BY o.city ORDER BY cm_per_night_order ASC LIMIT 1;` |
| 8 | 85.72% (7,687/8,968 customers) | `SELECT 100.0*AVG(CASE WHEN night_orders>=2 THEN 1.0 ELSE 0 END) FROM (SELECT customer_id, COUNT(*) night_orders FROM post_launch_delivered WHERE is_night=1 GROUP BY customer_id);` |
| 9 | Night 2.72%; Day 1.81% | `SELECT is_night, 100.0*SUM(refunded_gmv)/SUM(gmv) FROM post_launch_delivered GROUP BY is_night;` |
| 10 | 3,702 total duplicate order rows removed (1,133 exact duplicate rows plus 2,569 duplicate order-id copies) | `SELECT COUNT(*)-COUNT(DISTINCT order_id) AS duplicate_order_rows FROM raw_orders;` |
| 11 | 102,224 | `SELECT COUNT(*) FROM raw_orders WHERE created_at LIKE '%Z';` |
| 12 | Free delivery 0.7467 night orders/assigned user; Control 0.6501; lift 14.85% | `SELECT experiment_group, COUNT(DISTINCT customer_id) assigned_users, SUM(night_orders)*1.0/COUNT(DISTINCT customer_id) night_orders_per_user FROM experiment_user_rollup GROUP BY experiment_group;` |
