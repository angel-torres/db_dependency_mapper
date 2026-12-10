CREATE TABLE raw_orders (
    order_id INT PRIMARY KEY,
    customer_id INT,
    order_total DECIMAL(10, 2),
    created_at TIMESTAMP
);

CREATE TABLE raw_customers (
    customer_id INT PRIMARY KEY,
    region VARCHAR(50),
    tier VARCHAR(20)
);