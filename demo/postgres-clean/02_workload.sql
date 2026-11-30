SELECT customer_id, label FROM public.customers WHERE customer_id = 1;
SELECT order_id, amount_decimal FROM public.orders WHERE customer_id = 1;
SELECT country_ref, label FROM public.countries WHERE country_ref = 'AR';
