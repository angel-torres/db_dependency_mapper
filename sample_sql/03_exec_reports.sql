CREATE VIEW rpt_quarterly_revenue AS
SELECT
    region,
    SUM(order_total) AS total_revenue
FROM stg_customer_orders
GROUP BY region;