CREATE VIEW stg_customer_orders AS
SELECT
    o.order_id,
    o.order_total,
    c.region,
    c.tier
FROM raw_orders o
JOIN raw_customers c ON o.customer_id = c.customer_id;