-- Dimension offres historisée (SCD2) : chaque changement de prix crée une version.
{{ scd2(ref('stg_offering_history'), 'offering_key', ['offering_name', 'category', 'cast(unit_price as varchar)']) }}
