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
RUN_RESULTS = ROOT / "transform" / "target" / "run_results.json"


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
    if not RUN_RESULTS.exists():
        return {}
    results = json.loads(RUN_RESULTS.read_text(encoding="utf-8"))
    tests = [r for r in results["results"] if r["unique_id"].startswith("test.")]
    return {
        "generated_at": results["metadata"]["generated_at"],
        "tests_total": len(tests),
        "tests_passed": sum(r["status"] == "pass" for r in tests),
        "tests_failed": [r["unique_id"].split(".")[2] for r in tests if r["status"] in ("fail", "error")],
        "models_built": sum(r["unique_id"].startswith(("model.", "snapshot.")) for r in results["results"]),
    }


def export(output: Path = OUTPUT) -> Path:
    database = os.getenv("PULSE_WAREHOUSE", str(WAREHOUSE_PATH))
    con = duckdb.connect(database, read_only=True)
    payload: dict = {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "quality": _quality_summary(),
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
            "by_category": _rows(con, f"""
                select category, sum(amount) as revenue, count(*) as transactions
                from gold.fct_transactions
                where industry = ? and is_completed and {window}
                group by 1 order by revenue desc
            """, [industry, last_day]),
            "by_channel": _rows(con, f"""
                select channel, count(*) as transactions, avg((not is_completed)::int) as failure_rate
                from gold.fct_transactions
                where industry = ? and {window}
                group by 1 order by transactions desc
            """, [industry, last_day]),
            "rating_by_segment": _rows(con, """
                select customer_segment_at_feedback as segment, avg(rating) as avg_rating, count(*) as reviews
                from gold.fct_feedback where industry = ?
                group by 1 order by reviews desc
            """, [industry]),
            "latest_reviews": _rows(con, """
                select feedback_date, rating, comment
                from gold.fct_feedback where industry = ? and comment is not null
                order by submitted_at desc limit 6
            """, [industry]),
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
        }

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return output
