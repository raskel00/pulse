"""Entrepôt de l'analyste : les tables Gold de Pulse, chargées en mémoire et verrouillées.

Les tables viennent des fichiers Parquet publiés chaque nuit avec le tableau de bord
(ou d'un dossier local). Une fois chargées, tout accès aux fichiers et au réseau est
coupé : une requête générée par l'IA ne peut lire que ces tables.
"""
from __future__ import annotations

import os
import urllib.request
from pathlib import Path

import duckdb

DEFAULT_SOURCE = "https://raskel00.github.io/pulse/data/gold"
TABLES = ["fct_transactions", "fct_feedback", "dim_customers", "dim_offerings", "mart_daily_kpis", "mart_feedback_themes"]


def _fetch(source: str, table: str, cache_dir: Path) -> Path:
    if not source.startswith("http"):
        return Path(source) / f"{table}.parquet"
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f"{table}.parquet"
    urllib.request.urlretrieve(f"{source}/{table}.parquet", target)  # noqa: S310 (source fixe, https)
    return target


def connect(source: str | None = None, cache_dir: Path = Path("/tmp/pulse-gold")) -> duckdb.DuckDBPyConnection:
    source = source or os.getenv("PULSE_GOLD_SOURCE", DEFAULT_SOURCE)
    con = duckdb.connect(":memory:")
    for table in TABLES:
        path = _fetch(source, table, cache_dir)
        con.execute(f"create table {table} as select * from read_parquet('{path}')")
    # Verrouillage : plus de lecture de fichiers, plus d'extensions, plus de changement de réglages.
    con.execute("set enable_external_access = false")
    con.execute("set autoinstall_known_extensions = false")
    con.execute("set autoload_known_extensions = false")
    con.execute("set lock_configuration = true")
    return con


def describe(con: duckdb.DuckDBPyConnection, industry: str) -> str:
    """Le catalogue donné à l'IA : tables, colonnes, types et valeurs possibles des colonnes texte."""
    lines = []
    for table in TABLES:
        columns = con.execute(f"describe {table}").fetchall()
        lines.append(f"TABLE {table}")
        for name, dtype, *_ in columns:
            hint = ""
            if dtype == "VARCHAR" and not name.endswith(("_key", "_id", "comment", "name")):
                where = "where industry = ?" if any(c[0] == "industry" for c in columns) else ""
                params = [industry] if where else []
                values = con.execute(
                    f"select distinct {name} from {table} {where} order by 1 limit 13", params
                ).fetchall()
                if len(values) <= 12:
                    hint = "  valeurs: " + ", ".join(repr(v[0]) for v in values if v[0] is not None)
            lines.append(f"  - {name} {dtype}{hint}")
    return "\n".join(lines)
