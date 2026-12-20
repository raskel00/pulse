{{
    config(
        materialized='incremental',
        unique_key='feedback_key',
        incremental_strategy='delete+insert'
    )
}}
-- Retours clients, reliés à la transaction et au segment du client au moment de l'avis (SCD2).
select
    feedback.feedback_key,
    feedback.industry,
    feedback.transaction_key,
    feedback.customer_key,
    customers.segment                             as customer_segment_at_feedback,
    cast(feedback.submitted_at as date)           as feedback_date,
    feedback.submitted_at,
    feedback.rating,
    feedback.comment,
    feedback.batch_date
from {{ ref('stg_feedback') }} as feedback
left join {{ ref('dim_customers') }} as customers
    on customers.customer_key = feedback.customer_key
   and feedback.submitted_at >= customers.valid_from
   and (feedback.submitted_at < customers.valid_to or customers.valid_to is null)
{% if is_incremental() %}
where feedback.batch_date >= (select max(batch_date) from {{ this }})
{% endif %}
