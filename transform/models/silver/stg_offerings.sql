-- Dernière version connue de chaque offre.
select * from {{ ref('stg_offering_history') }}
qualify row_number() over (partition by offering_key order by batch_date desc) = 1
