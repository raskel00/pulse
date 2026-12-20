"""Garde-fous sur le SQL écrit par l'IA, avant toute exécution."""
from __future__ import annotations

import re

from pulse_analyst.warehouse import TABLES

FORBIDDEN = re.compile(
    r"\b(attach|detach|copy|export|import|install|load|pragma|set|reset|call|create|insert|update|delete|"
    r"drop|alter|truncate|vacuum|checkpoint|grant|use|read_\w+|glob|httpfs|getenv)\b",
    re.IGNORECASE,
)
MAX_ROWS = 500


class UnsafeQuery(ValueError):
    pass


def _strip_literals(sql: str) -> str:
    return re.sub(r"'(?:[^']|'')*'", "''", sql)


def check(sql: str) -> str:
    """Renvoie une requête sûre (lecture seule, tables autorisées, nombre de lignes limité)."""
    cleaned = sql.strip().rstrip(";").strip()
    cleaned = re.sub(r"^```(?:sql)?|```$", "", cleaned, flags=re.IGNORECASE).strip()
    bare = _strip_literals(cleaned)
    if ";" in bare:
        raise UnsafeQuery("Une seule requête à la fois.")
    if not re.match(r"^(select|with)\b", bare, re.IGNORECASE):
        raise UnsafeQuery("Seules les requêtes de lecture (SELECT) sont autorisées.")
    if FORBIDDEN.search(re.sub(r"--[^\n]*|/\*.*?\*/", " ", bare, flags=re.DOTALL)):
        raise UnsafeQuery("La requête contient une instruction interdite.")
    # Toute table citée après FROM ou JOIN doit être une table Gold (ou un alias de CTE).
    ctes = set(re.findall(r"\b(\w+)\s+as\s*\(", bare, re.IGNORECASE))
    for name in re.findall(r"\b(?:from|join)\s+([\w.\"]+)", bare, re.IGNORECASE):
        name = name.strip('"').split(".")[-1]
        if name.lower() not in TABLES and name not in ctes and name != "(":
            raise UnsafeQuery(f"Table non autorisée : {name}")
    return f"select * from ({cleaned}) as answer limit {MAX_ROWS}"
