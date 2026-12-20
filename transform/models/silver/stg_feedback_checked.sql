-- Retours clients dédoublonnés et typés, avec la raison du rejet si une règle échoue.
with typed as (
    select
        industry || '|' || feedback_id            as feedback_key,
        industry,
        feedback_id,
        industry || '|' || transaction_id         as transaction_key,
        industry || '|' || customer_id            as customer_key,
        try_cast(submitted_at as timestamp)       as submitted_at,
        try_cast(rating as integer)               as rating,
        nullif(trim(comment), '')                 as comment,
        cast(batch_date as date)                  as batch_date,
        source_file
    from {{ source('bronze', 'feedback') }}
    {{ latest_row('industry, feedback_id') }}
)

select
    typed.*,
    case
        when submitted_at is null                     then 'date invalide'
        when rating is null or rating not between 1 and 5 then 'note hors échelle'
    end as rejection_reason
from typed
