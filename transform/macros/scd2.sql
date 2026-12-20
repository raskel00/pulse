{#
  SCD2 reconstruit à partir de l'historique Bronze (journal de changements).
  Contrairement aux snapshots dbt, le résultat est idempotent : on peut tout
  reconstruire depuis zéro, et un historique chargé d'un coup est daté correctement.

  relation    : modèle avec une ligne par clé et par lot
  key         : clé métier
  tracked     : colonnes dont un changement crée une nouvelle version
  first_from  : expression de début de la première version (sinon la date du lot)
#}
{% macro scd2(relation, key, tracked, first_from=none) %}
with changes as (
    select
        *,
        md5(concat_ws('|', {{ tracked | join(', ') }})) as _version_hash,
        lag(md5(concat_ws('|', {{ tracked | join(', ') }})))
            over (partition by {{ key }} order by batch_date) as _previous_hash,
        row_number() over (partition by {{ key }} order by batch_date) as _row_number
    from {{ relation }}
),

versions as (
    select
        * exclude (_previous_hash, _row_number),
        case
            when _row_number = 1 {% if first_from %}then least({{ first_from }}, cast(batch_date as timestamp)){% else %}then cast(batch_date as timestamp){% endif %}
            else cast(batch_date as timestamp)
        end as valid_from
    from changes
    where _previous_hash is null or _previous_hash <> _version_hash
)

select
    md5({{ key }} || '|' || cast(valid_from as varchar)) as version_key,
    * exclude (_version_hash),
    lead(valid_from) over (partition by {{ key }} order by valid_from) as valid_to,
    lead(valid_from) over (partition by {{ key }} order by valid_from) is null as is_current
from versions
{% endmacro %}
