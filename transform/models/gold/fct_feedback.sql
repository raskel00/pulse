{{
    config(
        materialized='incremental',
        unique_key='feedback_key',
        incremental_strategy='delete+insert',
        on_schema_change='append_new_columns'
    )
}}
-- Retours clients, reliés au segment du client au moment de l'avis (SCD2) et enrichis par l'IA (thème, sentiment).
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
    ai.theme,
    ai.sentiment,
    ai.sentiment_score,
    ai.theme_confidence,
    feedback.batch_date
from {{ ref('stg_feedback') }} as feedback
left join {{ ref('dim_customers') }} as customers
    on customers.customer_key = feedback.customer_key
   and feedback.submitted_at >= customers.valid_from
   and (feedback.submitted_at < customers.valid_to or customers.valid_to is null)
left join {{ source('ai', 'feedback_enrichment') }} as ai
    on ai.feedback_key = feedback.feedback_key
{% if is_incremental() %}
where feedback.batch_date >= (select max(batch_date) from {{ this }})
{% endif %}
