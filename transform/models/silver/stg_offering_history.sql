-- Une ligne par offre et par lot reçu (le catalogue complet arrive chaque jour).
select
    industry || '|' || offering_id                as offering_key,
    industry,
    offering_id,
    trim(offering_name)                           as offering_name,
    trim(category)                                as category,
    cast(unit_price as decimal(18, 2))            as unit_price,
    cast(batch_date as date)                      as batch_date
from {{ source('bronze', 'offerings') }}
{{ latest_row('industry, offering_id, batch_date') }}
