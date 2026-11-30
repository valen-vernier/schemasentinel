SELECT SLEEP(0.25) AS pause_ms, c.customer_id FROM demo.customers AS c LIMIT 1;
SELECT SLEEP(0.25) AS pause_ms, COUNT(*) AS row_count FROM demo.settings;
SELECT SLEEP(0.25) AS pause_ms, COUNT(*) AS row_count FROM demo.legacy_notes_dump;
SELECT COUNT(*) AS joined_rows FROM demo.orders AS o JOIN demo.order_items AS oi ON oi.order_id = o.order_id WHERE o.status_txt = 'shipped';
SELECT COUNT(*) AS joined_rows FROM demo.customers AS c LEFT JOIN demo.addresses AS a ON a.customer_id = c.customer_id WHERE c.country_code = 'AR';
