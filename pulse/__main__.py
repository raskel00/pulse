"""Ligne de commande Pulse.

    python -m pulse generate --days 90          # historique de 90 jours
    python -m pulse generate --chaos            # la journée d'hier, avec erreurs injectées
    python -m pulse ingest                      # landing -> bronze
    python -m pulse export                      # gold -> dashboard/data/pulse.json
    python -m pulse daily                       # generate (hier) + ingest + dbt build + export
    python -m pulse publish                     # tables Gold -> Databricks (Delta, Unity Catalog)
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

from pulse.contracts import available_industries
from pulse.generator import generate_range
from pulse.ingest import run_ingestion

DBT_DIR = Path(__file__).resolve().parent.parent / "transform"


def _industries(value: str) -> list[str]:
    return available_industries() if value == "all" else value.split(",")


def cmd_generate(args: argparse.Namespace) -> None:
    end = date.fromisoformat(args.end) if args.end else date.today() - timedelta(days=1)
    start = date.fromisoformat(args.start) if args.start else end - timedelta(days=args.days - 1)
    for industry in _industries(args.industry):
        paths = generate_range(industry, start, end, chaos=args.chaos, chaos_every=args.chaos_every)
        print(f"{industry} : {len(paths)} jour(s) générés ({start} -> {end})")


def cmd_ingest(args: argparse.Namespace) -> None:
    result = run_ingestion(_industries(args.industry))
    result.pop("load_info", None)
    print("Lignes chargées en Bronze :", result or "aucune (rien de nouveau)")


def cmd_dbt(_: argparse.Namespace) -> None:
    # Silver d'abord, puis l'IA enrichit les avis validés, puis Gold les utilise.
    subprocess.run(["dbt", "build", "--select", "models/silver"], cwd=DBT_DIR, check=True)
    # dbt réécrit run_results.json à chaque appel : on garde celui de Silver pour la page qualité.
    shutil.copy(DBT_DIR / "target" / "run_results.json", DBT_DIR / "target" / "run_results_silver.json")
    cmd_enrich(_)
    subprocess.run(["dbt", "build", "--exclude", "models/silver"], cwd=DBT_DIR, check=True)


def cmd_enrich(_: argparse.Namespace) -> None:
    from pulse.enrich import run_enrichment
    from pulse.evaluate import LABELS_DIR, run_evaluation

    print("Avis enrichis par l'IA :", run_enrichment())
    if any(LABELS_DIR.glob("*/*.csv")):
        print("Précision de l'IA :", run_evaluation())


def cmd_export(_: argparse.Namespace) -> None:
    from pulse.export import export

    print("Tableau de bord mis à jour :", export())


def cmd_publish(args: argparse.Namespace) -> None:
    import json
    import os

    from pulse.databricks import publish

    if not (os.getenv("DATABRICKS_HOST") and os.getenv("DATABRICKS_TOKEN")):
        sys.exit("DATABRICKS_HOST et DATABRICKS_TOKEN ne sont pas configurés.")
    gold = Path(args.gold)
    summary = publish(gold)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    print(f"{len(summary['tables'])} tables publiées dans Databricks.")


def cmd_daily(args: argparse.Namespace) -> None:
    args.days, args.start, args.end = 1, None, None
    cmd_generate(args)
    cmd_ingest(args)
    cmd_dbt(args)
    cmd_export(args)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="pulse")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Génère des exports synthétiques")
    gen.add_argument("--industry", default="all")
    gen.add_argument("--days", type=int, default=1)
    gen.add_argument("--start", help="Premier jour (AAAA-MM-JJ), remplace --days")
    gen.add_argument("--end", help="Dernier jour (AAAA-MM-JJ), hier par défaut")
    gen.add_argument("--chaos-every", type=int, default=0, help="Erreurs injectées un jour sur N")
    gen.add_argument("--chaos", action="store_true", help="Injecte des erreurs de qualité")
    gen.set_defaults(func=cmd_generate)

    ing = sub.add_parser("ingest", help="Charge les nouveaux lots en Bronze")
    ing.add_argument("--industry", default="all")
    ing.set_defaults(func=cmd_ingest)

    sub.add_parser("transform", help="dbt build Silver, IA, puis Gold (avec tests)").set_defaults(func=cmd_dbt)
    sub.add_parser("enrich", help="Sentiment et thème des avis, puis mesure de précision").set_defaults(func=cmd_enrich)

    sub.add_parser("export", help="Exporte Gold vers le tableau de bord").set_defaults(func=cmd_export)

    pub = sub.add_parser("publish", help="Publie les tables Gold dans Databricks (tables Delta)")
    pub.add_argument("--gold", default="dashboard/data/gold")
    pub.add_argument("--output", default="dashboard/data/warehouse.json")
    pub.set_defaults(func=cmd_publish)

    daily = sub.add_parser("daily", help="Le run quotidien complet")
    daily.add_argument("--industry", default="all")
    daily.add_argument("--chaos", action="store_true")
    daily.add_argument("--chaos-every", type=int, default=0)
    daily.set_defaults(func=cmd_daily)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
