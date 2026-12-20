select * exclude (rejection_reason)
from {{ ref('stg_feedback_checked') }}
where rejection_reason is null
