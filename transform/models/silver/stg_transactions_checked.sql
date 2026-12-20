-- Transactions dédoublonnées et typées, avec la raison du rejet si une règle échoue.
with typed as (
    select
        industry || '|' || transaction_id         as transaction_key,
        industry,
        transaction_id,
        industry || '|' || customer_id            as customer_key,
        industry || '|' || offering_id            as offering_key,
        try_cast(transacted_at as timestamp)      as transacted_at,
        try_cast(quantity as integer)             as quantity,
        try_cast(amount as decimal(18, 2))        as amount,
        trim(channel)                             as channel,
        trim(status)                              as status,
        cast(batch_date as date)                  as batch_date,
        source_file
    from {{ source('bronze', 'transactions') }}
    {{ latest_row('industry, transaction_id') }}
)

select
    typed.*,
    case
        when transacted_at is null                    then 'date invalide'
        when amount is null or amount < 0             then 'montant négatif ou invalide'
        when quantity is null or quantity <= 0        then 'quantité invalide'
        when customers.customer_key is null           then 'client inconnu'
        when offerings.offering_key is null           then 'offre inconnue'
    end as rejection_reason
from typed
left join {{ ref('stg_customers') }} as customers using (customer_key)
left join {{ ref('stg_offerings') }} as offerings using (offering_key)
