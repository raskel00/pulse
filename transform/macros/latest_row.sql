{# Garde la dernière version connue de chaque clé (le lot le plus récent gagne). #}
{% macro latest_row(partition_by) -%}
qualify row_number() over (
    partition by {{ partition_by }}
    order by batch_date desc, loaded_at desc, _dlt_load_id desc
) = 1
{%- endmacro %}
