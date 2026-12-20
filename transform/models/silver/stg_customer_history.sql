-- Une ligne par client et par lot reçu : le journal de changements qui alimente le SCD2.
select
    industry || '|' || customer_id                as customer_key,
    industry,
    customer_id,
    trim(customer_name)                           as customer_name,
    trim(city)                                    as city,
    trim(segment)                                 as segment,
    cast(signed_up_at as timestamp)               as signed_up_at,
    cast(batch_date as date)                      as batch_date
from {{ source('bronze', 'customers') }}
{{ latest_row('industry, customer_id, batch_date') }}
