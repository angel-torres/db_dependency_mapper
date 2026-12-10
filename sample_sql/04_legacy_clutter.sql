-- Forgotten table and view from a 2019 migration; nothing reads from them
CREATE TABLE tmp_orders_backup_2019 (
    order_id INT
);

CREATE VIEW v_deprecated_regional_check AS
SELECT * FROM tmp_orders_backup_2019;