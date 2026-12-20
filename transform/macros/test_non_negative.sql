{# Test générique : la colonne ne contient aucune valeur négative. #}
{% test non_negative(model, column_name) %}
select * from {{ model }} where {{ column_name }} < 0
{% endtest %}
