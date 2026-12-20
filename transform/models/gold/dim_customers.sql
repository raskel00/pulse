-- Dimension clients historisée (SCD2) : une ligne par version (changement de nom, ville ou segment).
{{ scd2(ref('stg_customer_history'), 'customer_key', ['customer_name', 'city', 'segment'], first_from='signed_up_at') }}
