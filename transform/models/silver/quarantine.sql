-- Toutes les lignes rejetées, avec leur raison : alimente la page qualité.
select 'transactions' as entity, industry, transaction_id as record_id, batch_date, source_file, rejection_reason
from {{ ref('stg_transactions_checked') }}
where rejection_reason is not null
union all
select 'feedback', industry, feedback_id, batch_date, source_file, rejection_reason
from {{ ref('stg_feedback_checked') }}
where rejection_reason is not null
