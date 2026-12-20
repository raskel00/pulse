-- Transactions valides uniquement : ce que voit la couche Gold.
select * exclude (rejection_reason)
from {{ ref('stg_transactions_checked') }}
where rejection_reason is null
