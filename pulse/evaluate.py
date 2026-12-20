"""Mesure de la précision de l'IA, comparée aux vraies étiquettes des avis.

Le générateur connaît le thème et le sentiment réels de chaque avis (comme une
annotation humaine). On compare avec ce que l'IA a prédit, et le pipeline
échoue si la précision passe sous le seuil : une régression du modèle ou des
descriptions de thèmes ne peut pas partir en production sans qu'on le voie.
"""
from __future__ import annotations

import os
from pathlib import Path

import duckdb

from pulse.generator import LABELS_DIR
from pulse.ingest import WAREHOUSE_PATH

MIN_ACCURACY = float(os.getenv("PULSE_MIN_AI_ACCURACY", "0.80"))


def run_evaluation(database: str | None = None, labels_dir: Path = LABELS_DIR) -> dict:
    database = database or os.getenv("PULSE_WAREHOUSE", str(WAREHOUSE_PATH))
    con = duckdb.connect(database)
    files = str(labels_dir / "*" / "*.csv")
    con.execute(f"""
        create or replace table ai.ground_truth as
        select
            regexp_extract(filename, '([^/]+)/[^/]+\\.csv$', 1) as industry,
            feedback_id, theme, sentiment
        from read_csv('{files}', filename = true, all_varchar = true)
    """)
    con.execute("""
        create or replace table ai.evaluation as
        select
            e.industry,
            t.theme                      as true_theme,
            e.theme                      as predicted_theme,
            t.sentiment                  as true_sentiment,
            e.sentiment                  as predicted_sentiment,
            count(*)                     as reviews
        from ai.feedback_enrichment e
        join ai.ground_truth t
          on e.feedback_key = t.industry || '|' || t.feedback_id
        group by all
    """)
    rows = con.execute("""
        select industry,
               sum(reviews)                                                       as reviews,
               sum(reviews) filter (where true_theme = predicted_theme) / sum(reviews)          as theme_accuracy,
               sum(reviews) filter (where true_sentiment = predicted_sentiment) / sum(reviews)  as sentiment_accuracy
        from ai.evaluation group by 1 order by 1
    """).fetchall()
    con.close()

    results = {
        industry: {"reviews": int(n), "theme_accuracy": round(theme, 4), "sentiment_accuracy": round(sentiment, 4)}
        for industry, n, theme, sentiment in rows
    }
    failures = [
        f"{industry} : {metric} = {value:.1%}"
        for industry, scores in results.items()
        for metric, value in scores.items()
        if metric.endswith("accuracy") and value < MIN_ACCURACY
    ]
    if failures:
        raise SystemExit(f"Précision de l'IA sous le seuil de {MIN_ACCURACY:.0%} : " + ", ".join(failures))
    return results
