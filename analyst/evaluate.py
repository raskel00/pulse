"""Évalue l'analyste sur les 30 questions de questions.yml (exactitude du résultat).

    GEMINI_API_KEY=... python evaluate.py --source ../dashboard/data/gold --output ../dashboard/data/analyst_eval.json

Sans clé, --oracle remplace le modèle par les requêtes de référence : utile pour
vérifier que le jeu de questions et le harnais tournent.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

from pulse_analyst.agent import ask
from pulse_analyst.warehouse import connect

QUESTIONS = Path(__file__).with_name("questions.yml")


def normalise(df) -> list[tuple]:
    """Valeurs comparables : nombres arrondis, colonnes et lignes dans un ordre fixe."""
    rows = []
    for record in df.itertuples(index=False):
        values = []
        for value in record:
            if isinstance(value, float) and math.isnan(value):
                value = None
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                value = round(float(value), 1)
            values.append(str(value))
        rows.append(tuple(sorted(values)))
    return sorted(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", help="Dossier ou URL des fichiers Parquet Gold")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--oracle", action="store_true", help="Utilise les requêtes de référence au lieu du modèle")
    parser.add_argument("--pause", type=float, default=4.0, help="Secondes entre deux questions (quota gratuit)")
    args = parser.parse_args()

    con = connect(args.source)
    suite = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    details, passed = [], 0
    for industry, items in suite.items():
        for item in items:
            expected = normalise(con.execute(item["sql"]).df())
            llm = (lambda prompt, sql=item["sql"]: {"sql": sql, "explanation": "", "chart": {}}) if args.oracle else None
            answer = ask(con, item["question"], industry, **({"llm": llm} if llm else {}))
            ok = answer.data is not None and normalise(answer.data) == expected
            passed += ok
            details.append({"industry": industry, "question": item["question"], "correct": ok,
                            "sql": answer.sql, "error": answer.error})
            print(("OK  " if ok else "FAUX") + f" [{industry}] {item['question']}" + (f" -> {answer.error}" if answer.error else ""))
            if not args.oracle:
                time.sleep(args.pause)

    result = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "questions": len(details),
        "correct": passed,
        "accuracy": round(passed / len(details), 4),
        "details": details,
    }
    print(f"Exactitude : {passed}/{len(details)} ({result['accuracy']:.0%})")
    if args.output:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
