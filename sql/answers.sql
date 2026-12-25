-- Run after `python src/analysis.py`; tables are written to output/zippto.db.

-- Q1. Cleaned delivered orders, all 16 weeks.
SELECT COUNT(*) AS delivered_orders FROM cleaned_orders WHERE status='DELIVERED';

-- Q2. Net GMV by city since launch. Refunds are linked to base orders in the pipeline.
SELECT city, SUM(gmv)-SUM(refunded_gmv) AS net_gmv
FROM post_launch_delivered GROUP BY city ORDER BY net_gmv DESC;

-- Q3. Share of orders in the 00:00-03:59 IST window.
SELECT 100.0*SUM(is_night)/COUNT(*) AS night_order_share_pct FROM post_launch_delivered;

-- Q4. AOV night vs day.
SELECT is_night, AVG(gmv) AS average_order_value
FROM post_launch_delivered GROUP BY is_night;

-- Q5. On-time rate night vs day.
SELECT is_night,
       100.0*AVG(CASE WHEN delivered_minutes<=promised_minutes THEN 1.0 ELSE 0 END) AS on_time_pct
FROM post_launch_delivered GROUP BY is_night;

-- Q6. Contribution margin night vs day. The fixed night-store cost includes every enabled store-night,
-- even if that store-night has no orders. Dates are counted inclusively from launch to last post-launch date.
WITH launch_nights AS (
  SELECT CAST(julianday(MAX(DATE(created_at_ist)))-julianday('2026-09-28')+1 AS INTEGER) AS n_nights
  FROM post_launch_delivered
), city_fixed AS (
  SELECT city, COUNT(*) * (SELECT n_nights FROM launch_nights) * 2300.0 AS fixed_cost
  FROM stores WHERE night_enabled=1 GROUP BY city
)
SELECT is_night,
       (SUM(net_revenue)-SUM(rider_cost_per_order)-SUM(packaging_cost)
        -CASE WHEN is_night=1 THEN (SELECT SUM(fixed_cost) FROM city_fixed) ELSE 0 END)/COUNT(*) AS cm_per_order
FROM post_launch_delivered GROUP BY is_night;

-- Q7. City with the lowest night contribution margin per night order.
WITH launch_nights AS (
  SELECT CAST(julianday(MAX(DATE(created_at_ist)))-julianday('2026-09-28')+1 AS INTEGER) AS n_nights
  FROM post_launch_delivered
), city_fixed AS (
  SELECT s.city, COUNT(*) * (SELECT n_nights FROM launch_nights) * 2300.0 AS fixed_cost
  FROM stores s WHERE s.night_enabled=1 GROUP BY s.city
)
SELECT o.city,
       (SUM(o.net_revenue)-SUM(o.rider_cost_per_order)-SUM(o.packaging_cost)-MAX(c.fixed_cost))/COUNT(*) AS cm_per_night_order
FROM post_launch_delivered o JOIN city_fixed c ON c.city=o.city
WHERE o.is_night=1 GROUP BY o.city ORDER BY cm_per_night_order ASC LIMIT 1;

-- Q8. Night repeat rate.
SELECT 100.0*AVG(CASE WHEN night_orders>=2 THEN 1.0 ELSE 0 END) AS night_repeat_pct
FROM (SELECT customer_id, COUNT(*) AS night_orders
      FROM post_launch_delivered WHERE is_night=1 GROUP BY customer_id);

-- Q9. Refunded GMV as a percentage of GMV.
SELECT is_night, 100.0*SUM(refunded_gmv)/SUM(gmv) AS refund_rate_pct
FROM post_launch_delivered GROUP BY is_night;

-- Q10. Duplicate order rows removed (exact duplicates + repeated order IDs).
SELECT COUNT(*)-COUNT(DISTINCT order_id) AS duplicate_order_rows FROM raw_orders;

-- Q11. Raw rows whose timestamp is explicitly stamped in UTC.
SELECT COUNT(*) AS utc_timestamp_rows FROM raw_orders WHERE created_at LIKE '%Z';

-- Q12. Night orders per assigned user; zero-order assigned users remain in the denominator.
SELECT experiment_group, COUNT(DISTINCT customer_id) AS assigned_users,
       SUM(night_orders)*1.0/COUNT(DISTINCT customer_id) AS night_orders_per_assigned_user
FROM experiment_user_rollup GROUP BY experiment_group;
