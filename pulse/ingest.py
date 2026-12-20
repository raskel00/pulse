"""Ingestion : landing (CSV natifs) -> couche Bronze de l'entrepôt.

Le contrat est appliqué à l'entrée : chaque colonne native est renommée vers
son champ commun, et un fichier qui ne respecte pas le contrat est refusé.
Les valeurs restent du texte brut : le typage se fait en Silver, avec dbt.
"""
from __future__ import annotations

import csv
import os
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

import dlt

from pulse.contracts import Contract, ContractError, available_industries, load_contract
from pulse.generator import LANDING_DIR

WAREHOUSE_PATH = Path(__file__).resolve().parent.parent / "data" / "warehouse" / "pulse.duckdb"


def warehouse_destination():
    """DuckDB en local, MotherDuck si un jeton est fourni (même code)."""
    if os.getenv("MOTHERDUCK_TOKEN"):
        return dlt.destinations.motherduck(os.getenv("PULSE_MOTHERDUCK_DB", "md:pulse"))
    WAREHOUSE_PATH.parent.mkdir(parents=True, exist_ok=True)
    return dlt.destinations.duckdb(str(WAREHOUSE_PATH))


def read_batch(contract: Contract, entity_name: str, batch_dir: Path) -> Iterator[dict]:
    entity = contract.entities[entity_name]
    path = batch_dir / entity.file
    if not path.exists():
        raise ContractError(f"{contract.industry} {batch_dir.name} : fichier manquant {entity.file}")

    loaded_at = datetime.now(timezone.utc).isoformat()
    mapping = entity.native_to_canonical
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [native for native in mapping if native not in (reader.fieldnames or [])]
        if missing:
            raise ContractError(f"{path} : colonnes attendues absentes {missing}")
        for row in reader:
            record = {mapping[native]: value for native, value in row.items() if native in mapping}
            record.update(
                industry=contract.industry,
                batch_date=batch_dir.name,
                source_file=f"{contract.industry}/{batch_dir.name}/{entity.file}",
                loaded_at=loaded_at,
            )
            yield record


@dlt.source(name="pulse_landing")
def landing_source(industries: list[str], landing_dir: Path = LANDING_DIR):
    contracts = {industry: load_contract(industry) for industry in industries}

    def make_resource(entity_name: str):
        @dlt.resource(name=entity_name, write_disposition="append")
        def resource():
            # L'état dlt retient les lots déjà chargés : un relancement ne crée pas de doublon.
            state = dlt.current.resource_state().setdefault("loaded_batches", [])
            for industry, contract in contracts.items():
                root = landing_dir / industry
                if not root.exists():
                    continue
                for batch_dir in sorted(p for p in root.iterdir() if p.is_dir()):
                    key = f"{industry}/{batch_dir.name}"
                    if key in state:
                        continue
                    yield from read_batch(contract, entity_name, batch_dir)
                    state.append(key)

        return resource

    return [make_resource(name) for name in ("customers", "offerings", "transactions", "feedback")]


def run_ingestion(industries: list[str] | None = None) -> dict:
    industries = industries or available_industries()
    pipeline = dlt.pipeline(
        pipeline_name="pulse",
        destination=warehouse_destination(),
        dataset_name="bronze",
    )
    info = pipeline.run(landing_source(industries))
    row_counts = pipeline.last_trace.last_normalize_info.row_counts
    return {name: count for name, count in row_counts.items() if not name.startswith("_dlt")} | {
        "load_info": str(info)
    }
