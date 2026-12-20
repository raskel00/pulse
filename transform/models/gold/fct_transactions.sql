{{
    config(
        materialized='incremental',
        unique_key='transaction_key',
        incremental_strategy='delete+insert',
        on_schema_change='append_new_columns'
    )
}}
-- Faits de transactions, chargés de façon incrémentale (seuls les nouveaux lots sont traités).
select
    transactions.transaction_key,
    transactions.industry,
    transactions.transaction_id,
    transactions.customer_key,
    transactions.offering_key,
    cast(transactions.transacted_at as date)      as transaction_date,
    transactions.transacted_at,
    transactions.quantity,
    transactions.amount,
    transactions.channel,
    transactions.status,
    transactions.status = first_status.status     as is_completed,
    offerings.category,
    offerings.offering_name,
    transactions.batch_date
from {{ ref('stg_transactions') }} as transactions
left join {{ ref('stg_offerings') }} as offerings
    on offerings.offering_key = transactions.offering_key
left join (
    -- Le statut « réussi » est celui qui revient le plus dans chaque industrie
    -- (Livrée, Checked out...) : pas de liste codée en dur par secteur.
    select industry, mode(status) as status
    from {{ ref('stg_transactions') }}
    group by industry
) as first_status
    on first_status.industry = transactions.industry
{% if is_incremental() %}
where transactions.batch_date >= (select max(batch_date) from {{ this }})
{% endif %}
