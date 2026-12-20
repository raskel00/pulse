"""L'analyste : question -> SQL -> vérification -> exécution -> réponse.

Si la requête échoue, l'erreur est renvoyée au modèle une fois pour qu'il la corrige.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import duckdb
import pandas as pd

from pulse_analyst.guard import UnsafeQuery, check
from pulse_analyst.llm import LLMError, generate_json
from pulse_analyst.warehouse import describe

PROMPT = """Tu es l'analyste de données de Pulse. Tu réponds à une question métier en écrivant
UNE requête SQL DuckDB en lecture seule sur les tables ci-dessous.

Règles :
- Filtre TOUJOURS sur industry = '{industry}'.
- Le chiffre d'affaires ne compte que les transactions réussies ; un nombre de transactions, de
  commandes ou de réservations les compte TOUTES (tous statuts) sauf si la question précise un statut.
- « Le mois dernier », « cette semaine » : calcule par rapport à la date la plus récente des données,
  (select max(transaction_date) from fct_transactions where industry = '{industry}'), pas à current_date.
- « Les N derniers jours » = N jours en comptant le plus récent :
  transaction_date > (date la plus récente) - INTERVAL N DAY.
- Pour l'historique des clients (SCD2), dim_customers a une ligne par version ; is_current = true pour l'état actuel.
- Arrondis les montants à 2 décimales et les parts en pourcentage à 1 décimale.
- Donne des noms de colonnes clairs, en snake_case, dans la langue de la question (français ou anglais).
- Limite à 50 lignes sauf si la question demande une série par jour.

Catalogue :
{catalog}

Réponds en JSON : {{"sql": "...", "explanation": "une phrase, dans la langue de la question, qui dit ce que montre le résultat",
"chart": {{"type": "line" | "bar" | "none", "x": "nom de colonne", "y": "nom de colonne"}}}}
{retry}
Question : {question}"""


@dataclass
class Answer:
    question: str
    sql: str = ""
    explanation: str = ""
    chart: dict = field(default_factory=dict)
    data: pd.DataFrame | None = None
    error: str = ""
    attempts: int = 0
    answer: str = ""  # la réponse en une ou deux phrases, avec les chiffres du résultat


def ask(con: duckdb.DuckDBPyConnection, question: str, industry: str, llm=generate_json) -> Answer:
    answer = Answer(question=question)
    catalog = describe(con, industry)
    retry = ""
    for attempt in range(2):
        answer.attempts = attempt + 1
        reply = llm(PROMPT.format(industry=industry, catalog=catalog, question=question, retry=retry))
        answer.sql = reply.get("sql", "")
        answer.explanation = reply.get("explanation", "")
        answer.chart = reply.get("chart") or {}
        try:
            safe_sql = check(answer.sql)
            answer.data = con.execute(safe_sql).df()
            answer.error = ""
            return answer
        except UnsafeQuery as error:
            answer.error = str(error)
            return answer  # une requête dangereuse n'est jamais réessayée
        except duckdb.Error as error:
            answer.error = str(error).split("\n")[0]
            retry = f"\nTa requête précédente a échoué :\n{answer.sql}\nErreur : {answer.error}\nCorrige-la.\n"
    return answer


SUMMARY_PROMPT = """Question d'un dirigeant : {question}

Résultat exact de la requête SQL ({rows} ligne(s), les premières ci-dessous) :
{table}

Réponds directement à la question en une ou deux phrases courtes, dans la langue de la question.
Commence par la réponse elle-même (par exemple « C'est le canal WhatsApp, avec 15,5 % d'échecs. »),
cite les chiffres exacts du résultat, avec des espaces entre milliers et une virgule décimale en français.
N'invente rien qui ne soit pas dans le résultat et ne décris pas le tableau ni le graphique.
Réponds en JSON : {{"answer": "..."}}"""


def summarize(answer: Answer, llm=generate_json, max_rows: int = 15) -> str:
    """Formule la réponse en clair à partir du résultat réel (et non de la requête)."""
    data = answer.data
    if answer.error or data is None:
        return ""
    if data.empty:
        answer.answer = "Aucune donnée ne correspond à cette question."
        return answer.answer
    table = data.head(max_rows).to_csv(index=False)
    try:
        reply = llm(SUMMARY_PROMPT.format(question=answer.question, rows=len(data), table=table))
        answer.answer = str(reply.get("answer", "")).strip()
    except LLMError:
        answer.answer = ""
    if not answer.answer and data.shape == (1, 1):
        answer.answer = f"{data.columns[0].replace('_', ' ').capitalize()} : {data.iloc[0, 0]}"
    return answer.answer
