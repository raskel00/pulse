"""Interface de l'analyste IA de Pulse (Streamlit, hébergée sur Streamlit Community Cloud)."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from pulse_analyst.agent import ask, summarize
from pulse_analyst.llm import LLMError
from pulse_analyst.warehouse import connect

# Langue : ?lang=en dans l'adresse (le tableau de bord la transmet), français par défaut.
EN = st.query_params.get("lang") == "en"


def tr(fr: str, en: str) -> str:
    return en if EN else fr


INDUSTRIES = {"ecommerce": "E-commerce", "hospitality": tr("Hôtellerie", "Hospitality")}
EXAMPLES_EN = {
    "ecommerce": [
        "What was revenue over the last 30 days?",
        "Which channel has the highest failure rate?",
        "How many negative reviews per theme?",
        "Daily revenue over the last 60 days",
    ],
    "hospitality": [
        "Which hotel brings in the most revenue?",
        "What is the cancellation rate by booking channel?",
        "Which theme gets the most negative reviews?",
        "Bookings per day over the last month",
    ],
}
EXAMPLES = {
    "ecommerce": [
        "Quel est le chiffre d'affaires des 30 derniers jours ?",
        "Quel canal a le taux d'échec le plus élevé ?",
        "Combien d'avis négatifs par thème ?",
        "Chiffre d'affaires par jour sur les 60 derniers jours",
    ],
    "hospitality": [
        "Quel hôtel rapporte le plus ?",
        "What is the cancellation rate by booking channel?",
        "Which theme gets the most negative reviews?",
        "Réservations par jour sur le dernier mois",
    ],
}
EXAMPLES = EXAMPLES_EN if EN else EXAMPLES
MAX_QUESTIONS = 20  # par visiteur et par session : protège le quota gratuit du modèle

st.set_page_config(page_title=tr("Pulse · Analyste IA", "Pulse · AI analyst"), page_icon="📈", layout="wide")


@st.cache_resource(ttl=6 * 3600)
def warehouse():
    return connect()


def label(column: str) -> str:
    return column.replace("_", " ").capitalize()


def chart(data: pd.DataFrame, kind: str, x: str, y: str):
    """Graphique lisible sans survol : barres horizontales triées et chiffrées, ou courbe datée."""
    if kind == "line":
        temporal = pd.api.types.is_datetime64_any_dtype(data[x]) or "date" in x or "jour" in x or "day" in x
        return (alt.Chart(data).mark_line(strokeWidth=2, point=len(data) <= 31)
                .encode(x=alt.X(f"{x}:{'T' if temporal else 'O'}", title=None),
                        y=alt.Y(f"{y}:Q", title=label(y), scale=alt.Scale(zero=True)),
                        tooltip=[x, y])
                .properties(height=320))
    rows = data.sort_values(y, ascending=False).head(25)
    base = alt.Chart(rows).encode(
        y=alt.Y(f"{x}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260, labelFontSize=13)),
        x=alt.X(f"{y}:Q", title=label(y), scale=alt.Scale(zero=True)),
        tooltip=list(rows.columns))
    bars = base.mark_bar(cornerRadiusEnd=4, color="#257de0")
    values = base.mark_text(align="left", dx=6, fontSize=13).encode(text=alt.Text(f"{y}:Q", format=",.4~f"))
    return (bars + values).properties(height=alt.Step(34))


st.title(tr("Analyste IA", "AI analyst"))
st.caption(tr("Posez une question sur les données de Pulse, en français ou en anglais. "
              "L'IA écrit la requête SQL, Pulse la vérifie et l'exécute, puis montre le résultat.",
              "Ask a question about Pulse's data, in English or French. "
              "The AI writes the SQL query, Pulse checks and runs it, then shows the answer."))

industry = st.segmented_control(tr("Industrie", "Industry"), list(INDUSTRIES), format_func=INDUSTRIES.get,
                                default="ecommerce", label_visibility="collapsed") or "ecommerce"
st.session_state.setdefault("history", [])
st.session_state.setdefault("asked", 0)

cols = st.columns(len(EXAMPLES[industry]))
clicked = None
for col, example in zip(cols, EXAMPLES[industry]):
    if col.button(example, width="stretch"):
        clicked = example
question = st.chat_input(tr("Votre question…", "Your question…")) or clicked

if question:
    if st.session_state.asked >= MAX_QUESTIONS:
        st.warning(tr("Limite de questions atteinte pour cette session de démonstration.", "Question limit reached for this demo session."))
    else:
        st.session_state.asked += 1
        with st.spinner(tr("L'analyste réfléchit…", "The analyst is thinking…")):
            try:
                answer = ask(warehouse(), question, industry)
                summarize(answer)
                st.session_state.history.insert(0, (industry, answer))
            except LLMError as error:
                st.error(str(error))

for industry_of_answer, answer in st.session_state.history:
    with st.container(border=True):
        st.markdown(f"**{answer.question}**  ·  {INDUSTRIES[industry_of_answer]}")
        if answer.error:
            st.error(tr("Je n'ai pas pu répondre : ", "I couldn't answer: ") + answer.error)
        else:
            if answer.answer:
                st.markdown(f"#### {answer.answer}")
            if answer.explanation:
                st.caption(answer.explanation)
            data, spec = answer.data, answer.chart or {}
            x, y = spec.get("x"), spec.get("y")
            if (spec.get("type") in ("line", "bar") and x in data.columns and y in data.columns and len(data) > 1
                    and pd.api.types.is_numeric_dtype(data[y])):
                st.altair_chart(chart(data, spec["type"], x, y), width="stretch")
            if len(data) == 1 and len(data.columns) == 1:
                value = data.iloc[0, 0]
                st.metric(label(data.columns[0]), (f"{value:,}" if EN else f"{value:,}".replace(",", " ")) if isinstance(value, (int, float)) else str(value))
            else:
                with st.expander(tr("Voir le tableau", "Show the table"), expanded=len(data) <= 12):
                    st.dataframe(data, hide_index=True, width="stretch")
        with st.expander(tr("Voir la requête SQL", "Show the SQL query")):
            st.code(answer.sql, language="sql")

st.divider()
st.caption(tr("Garde-fous : lecture seule, tables Gold uniquement, une requête à la fois, 500 lignes au plus, "
              "aucun accès aux fichiers ni au réseau. Code : github.com/raskel00/pulse",
              "Guardrails: read-only, Gold tables only, one query at a time, 500 rows max, "
              "no file or network access. Code: github.com/raskel00/pulse"))
