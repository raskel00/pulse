-- Ce dont parlent les clients, jour par jour : volume et sentiment de chaque thème.
select
    industry,
    feedback_date                                          as day,
    theme,
    count(*)                                               as reviews,
    count(*) filter (where sentiment = 'positive')         as positive_reviews,
    count(*) filter (where sentiment = 'negative')         as negative_reviews,
    avg(rating)                                            as avg_rating
from {{ ref('fct_feedback') }}
where theme is not null
group by all
