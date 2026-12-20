-- Indicateurs quotidiens par industrie : la table qui alimente le tableau de bord.
with sales as (
    select
        industry,
        transaction_date                                   as day,
        count(*)                                           as transactions,
        count(*) filter (where is_completed)               as completed_transactions,
        sum(amount) filter (where is_completed)            as revenue,
        count(distinct customer_key)                       as active_customers
    from {{ ref('fct_transactions') }}
    group by all
),

feedback as (
    select
        industry,
        feedback_date                                      as day,
        count(*)                                           as reviews,
        avg(rating)                                        as avg_rating,
        count(*) filter (where rating <= 2) / count(*)     as share_negative_reviews
    from {{ ref('fct_feedback') }}
    group by all
),

signups as (
    select industry, cast(signed_up_at as date) as day, count(*) as new_customers
    from {{ ref('dim_customers') }}
    where is_current
    group by all
)

select
    sales.industry,
    sales.day,
    sales.transactions,
    sales.completed_transactions,
    sales.revenue,
    sales.revenue / nullif(sales.completed_transactions, 0)            as average_order_value,
    1 - sales.completed_transactions / sales.transactions              as failure_rate,
    sales.active_customers,
    coalesce(signups.new_customers, 0)                                 as new_customers,
    coalesce(feedback.reviews, 0)                                      as reviews,
    feedback.avg_rating,
    feedback.share_negative_reviews
from sales
left join feedback using (industry, day)
left join signups using (industry, day)
