SELECT pg_sleep(0.25), c.customer_id FROM public.customers AS c LIMIT 1;
SELECT pg_sleep(0.25), (SELECT COUNT(*) FROM public.settings) AS row_count;
SELECT pg_sleep(0.25), (SELECT COUNT(*) FROM public.legacy_notes_dump) AS row_count;
SELECT COUNT(*) AS joined_rows FROM public.orders AS o JOIN public.order_items AS oi ON oi.order_id = o.order_id WHERE o.status_txt = 'shipped';
SELECT COUNT(*) AS joined_rows FROM public.customers AS c LEFT JOIN public.addresses AS a ON a.customer_id = c.customer_id WHERE c.country_code = 'AR';
