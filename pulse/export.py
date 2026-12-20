"""Export des tables Gold vers un fichier JSON lu par le tableau de bord statique.

Le site (dashboard/) n'a besoin d'aucun serveur : il est publié tel quel sur
GitHub Pages, donc il ne s'endort jamais et reste gratuit.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from pulse.contracts import available_industries, load_contract
from pulse.ingest import WAREHOUSE_PATH

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "dashboard" / "data" / "pulse.json"
RUN_RESULTS = [ROOT / "transform" / "target" / name for name in ("run_results_silver.json", "run_results.json")]


def _rows(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> list[dict]:
    relation = con.execute(sql, params or [])
    columns = [c[0] for c in relation.description]
    out = []
    for values in relation.fetchall():
        row = {}
        for column, value in zip(columns, values):
            if hasattr(value, "isoformat"):
                value = value.isoformat()
            elif value is not None and not isinstance(value, (int, str, bool)):
                value = round(float(value), 4)
            row[column] = value
        out.append(row)
    return out


def _quality_summary() -> dict:
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in RUN_RESULTS if p.exists()]
    if not runs:
        return {}
    results = [r for run in runs for r in run["results"]]
    tests = [r for r in results if r["unique_id"].startswith("test.")]
    return {
        "generated_at": max(run["metadata"]["generated_at"] for run in runs),
        "tests_total": len(tests),
        "tests_passed": sum(r["status"] == "pass" for r in tests),
        "tests_failed": [r["unique_id"].split(".")[2] for r in tests if r["status"] in ("fail", "error")],
        "models_built": sum(r["unique_id"].startswith("model.") for r in results),
    }


def _ai_evaluation(con: duckdb.DuckDBPyConnection, industry: str) -> dict | None:
    has_table = con.execute(
        "select count(*) from information_schema.tables where table_schema = 'ai' and table_name = 'evaluation'"
    ).fetchone()[0]
    if not has_table:
        return None
    rows = _rows(con, """
        select sum(reviews) as reviews,
               sum(reviews) filter (where true_theme = predicted_theme) / sum(reviews) as theme_accuracy,
               sum(reviews) filter (where true_sentiment = predicted_sentiment) / sum(reviews) as sentiment_accuracy
        from ai.evaluation where industry = ?
    """, [industry])
    per_theme = _rows(con, """
        select true_theme as theme, sum(reviews) as reviews,
               sum(reviews) filter (where true_theme = predicted_theme) / sum(reviews) as recall
        from ai.evaluation where industry = ? group by 1 order by 1
    """, [industry])
    return {**rows[0], "per_theme": per_theme, "model": "paraphrase-multilingual-MiniLM-L12-v2"} if rows and rows[0]["reviews"] else None


def export(output: Path = OUTPUT) -> Path:
    database = os.getenv("PULSE_WAREHOUSE", str(WAREHOUSE_PATH))
    con = duckdb.connect(database, read_only=True)
    payload: dict = {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "quality": _quality_summary(),
        "analyst_url": os.getenv("PULSE_ANALYST_URL"),
        "industries": {},
    }

    for industry in available_industries():
        contract = load_contract(industry)
        daily = _rows(con, """
            select day, revenue, transactions, completed_transactions, average_order_value,
                   failure_rate, active_customers, new_customers, reviews, avg_rating, share_negative_reviews
            from gold.mart_daily_kpis where industry = ? order by day
        """, [industry])
        if not daily:
            continue
        last_day = daily[-1]["day"]
        window = "transaction_date > cast(? as date) - interval 30 day"

        payload["industries"][industry] = {
            "display_name": contract.display_name,
            "currency": contract.currency,
            "last_day": last_day,
            "daily": daily,
            # Détail par jour : le navigateur agrège selon la période choisie (7, 30, 90 jours...).
            "daily_category": _rows(con, """
                select transaction_date as day, category, sum(amount) as revenue, count(*) as transactions
                from gold.fct_transactions where industry = ? and is_completed
                group by all order by day
            """, [industry]),
            "daily_channel": _rows(con, """
                select transaction_date as day, channel, count(*) as transactions,
                       count(*) filter (where not is_completed) as failed
                from gold.fct_transactions where industry = ?
                group by all order by day
            """, [industry]),
            "daily_rating": _rows(con, """
                select feedback_date as day, rating, count(*) as reviews
                from gold.fct_feedback where industry = ?
                group by all order by day
            """, [industry]),
            "customers_by_city": _rows(con, """
                select city, count(*) as customers
                from gold.dim_customers where industry = ? and is_current
                group by 1 order by customers desc
            """, [industry]),
            "customers_by_segment": _rows(con, """
                select segment, count(*) as customers, min(valid_from) as first_seen
                from gold.dim_customers where industry = ? and is_current
                group by 1 order by first_seen
            """, [industry]),
            "rating_by_segment": _rows(con, """
                select customer_segment_at_feedback as segment, avg(rating) as avg_rating, count(*) as reviews
                from gold.fct_feedback where industry = ?
                group by 1 order by reviews desc
            """, [industry]),
            "latest_reviews": _rows(con, """
                select feedback_date, rating, comment, customer_segment_at_feedback as segment, theme, sentiment
                from gold.fct_feedback where industry = ? and comment is not null
                order by submitted_at desc limit 120
            """, [industry]),
            "daily_theme": _rows(con, """
                select day, theme, reviews, positive_reviews, negative_reviews
                from gold.mart_feedback_themes where industry = ? order by day
            """, [industry]),
            "themes": list(contract.feedback_themes),
            "ai_evaluation": _ai_evaluation(con, industry),
            "quarantine": _rows(con, """
                select entity, rejection_reason, count(*) as rows, max(batch_date) as last_seen
                from silver.quarantine where industry = ?
                group by 1, 2 order by rows desc
            """, [industry]),
            "scd2": _rows(con, """
                select count(*) as versions, count(distinct customer_key) as customers,
                       count(*) - count(distinct customer_key) as changes
                from gold.dim_customers where industry = ?
            """, [industry])[0],
            "layers": _rows(con, """
                select 'Bronze' as layer, count(*) as rows from bronze.transactions where industry = ?
                union all select 'Silver', count(*) from silver.stg_transactions where industry = ?
                union all select 'Gold', count(*) from gold.fct_transactions where industry = ?
            """, [industry] * 3),
            "contract": {
                name: {"file": entity.file, "columns": entity.columns}
                for name, entity in contract.entities.items()
            },
        }

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    # Les tables Gold, publiées en Parquet avec le site : l'analyste IA les télécharge au démarrage.
    gold_dir = output.parent / "gold"
    gold_dir.mkdir(exist_ok=True)
    for table in GOLD_TABLES:
        con.execute(f"copy gold.{table} to '{gold_dir / table}.parquet' (format parquet, compression zstd)")
    con.close()
    return output


# Tables exposées à l'analyste IA : rien d'autre ne lui est accessible.
GOLD_TABLES = ["fct_transactions", "fct_feedback", "dim_customers", "dim_offerings", "mart_daily_kpis", "mart_feedback_themes"]
