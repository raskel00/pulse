-- Dernière version connue de chaque client.
select * from {{ ref('stg_customer_history') }}
qualify row_number() over (partition by customer_key order by batch_date desc) = 1
