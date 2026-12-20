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

from pulse_analyst.agent import Answer, ask
from pulse_analyst.llm import LLMError
from pulse_analyst.warehouse import connect

QUESTIONS = Path(__file__).with_name("questions.yml")


def _value(value) -> str:
    if isinstance(value, float) and math.isnan(value):
        value = None
    if hasattr(value, "normalize") and hasattr(value, "date") and value == value.normalize():
        value = value.date()  # une date seule s'écrit pareil, qu'elle vienne d'un DATE, d'un TIMESTAMP ou d'un texte
    if hasattr(value, "is_integer") or isinstance(value, int) and not isinstance(value, bool):
        value = round(float(value), 1)
    elif value is not None and type(value).__name__ == "Decimal":
        value = round(float(value), 1)
    return str(value)


def columns(df) -> list[list[str]]:
    """Chaque colonne devient la liste triée de ses valeurs normalisées."""
    return [sorted(_value(v) for v in df[c].tolist()) for c in df.columns]


def _same_columns(expected, actual) -> bool:
    remaining = columns(actual)
    for column in columns(expected):
        if column not in remaining:
            return False
        remaining.remove(column)
    return True


def _numbers(df) -> list[str]:
    return sorted(_value(v) for c in df.columns for v in df[c].tolist()
                  if isinstance(v, (int, float)) or type(v).__name__ == "Decimal")


def matches(expected, actual) -> bool:
    """Juste si la réponse contient le résultat attendu.

    - chaque colonne attendue se retrouve dans la réponse (colonnes en plus tolérées) ;
    - question « le plus / la plus » (une ligne attendue) : la réponse peut donner tout le
      classement, pourvu que sa première ligne soit la bonne ;
    - même chiffres présentés en colonnes au lieu de lignes (tableau croisé).
    """
    if actual is None or actual.empty:
        return False
    if len(actual) == len(expected) and _same_columns(expected, actual):
        return True
    if len(expected) == 1 and len(actual) > 1 and _same_columns(expected, actual.head(1)):
        return True
    numbers = _numbers(expected)
    return bool(numbers) and numbers == _numbers(actual)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", help="Dossier ou URL des fichiers Parquet Gold")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--oracle", action="store_true", help="Utilise les requêtes de référence au lieu du modèle")
    parser.add_argument("--pause", type=float, default=13.0, help="Secondes entre deux questions (quota gratuit)")
    args = parser.parse_args()

    con = connect(args.source)
    suite = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    details, passed = [], 0
    for industry, items in suite.items():
        for item in items:
            expected = con.execute(item["sql"]).df()
            llm = (lambda prompt, sql=item["sql"]: {"sql": sql, "explanation": "", "chart": {}}) if args.oracle else None
            started = time.monotonic()
            try:
                answer = ask(con, item["question"], industry, **({"llm": llm} if llm else {}))
            except LLMError as error:
                answer = Answer(question=item["question"], error=str(error))
            ok = matches(expected, answer.data)
            passed += ok
            details.append({"industry": industry, "question": item["question"], "correct": ok,
                            "sql": answer.sql, "error": answer.error})
            print(("OK  " if ok else "FAUX") + f" [{industry}] ({time.monotonic() - started:.0f} s) {item['question']}"
                  + (f" -> {answer.error}" if answer.error else ""), flush=True)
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
    unavailable = [d for d in details if d["error"].startswith(("Le modèle", "Réponse du modèle", "La clé"))]
    if unavailable:
        # Un quota dépassé ou une panne ne dit rien de la qualité de l'analyste : on ne publie pas ce score.
        print(f"{len(unavailable)} question(s) sans réponse du modèle : score non publié.")
        return
    if args.output:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
