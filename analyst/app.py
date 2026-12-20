"""Interface de l'analyste IA de Pulse (Streamlit, hébergée sur Hugging Face Spaces)."""
from __future__ import annotations

import streamlit as st

from pulse_analyst.agent import ask
from pulse_analyst.llm import LLMError
from pulse_analyst.warehouse import connect

INDUSTRIES = {"ecommerce": "E-commerce", "hospitality": "Hôtellerie"}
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
MAX_QUESTIONS = 20  # par visiteur et par session : protège le quota gratuit du modèle

st.set_page_config(page_title="Pulse · Analyste IA", page_icon="📈", layout="wide")


@st.cache_resource(ttl=6 * 3600)
def warehouse():
    return connect()


st.title("Analyste IA")
st.caption("Posez une question sur les données de Pulse, en français ou en anglais. "
           "L'IA écrit la requête SQL, Pulse la vérifie et l'exécute, puis montre le résultat.")

industry = st.segmented_control("Industrie", list(INDUSTRIES), format_func=INDUSTRIES.get,
                                default="ecommerce", label_visibility="collapsed") or "ecommerce"
st.session_state.setdefault("history", [])
st.session_state.setdefault("asked", 0)

cols = st.columns(len(EXAMPLES[industry]))
clicked = None
for col, example in zip(cols, EXAMPLES[industry]):
    if col.button(example, use_container_width=True):
        clicked = example
question = st.chat_input("Votre question…") or clicked

if question:
    if st.session_state.asked >= MAX_QUESTIONS:
        st.warning("Limite de questions atteinte pour cette session de démonstration.")
    else:
        st.session_state.asked += 1
        with st.spinner("L'analyste réfléchit…"):
            try:
                st.session_state.history.insert(0, (industry, ask(warehouse(), question, industry)))
            except LLMError as error:
                st.error(str(error))

for industry_of_answer, answer in st.session_state.history:
    with st.container(border=True):
        st.markdown(f"**{answer.question}**  ·  {INDUSTRIES[industry_of_answer]}")
        if answer.error:
            st.error(f"Je n'ai pas pu répondre : {answer.error}")
        else:
            if answer.explanation:
                st.write(answer.explanation)
            data, chart = answer.data, answer.chart or {}
            x, y = chart.get("x"), chart.get("y")
            if chart.get("type") in ("line", "bar") and x in data.columns and y in data.columns and len(data) > 1:
                plot = data.set_index(x)[[y]]
                (st.line_chart if chart["type"] == "line" else st.bar_chart)(plot)
            if len(data) == 1 and len(data.columns) == 1:
                st.metric(data.columns[0].replace("_", " "), f"{data.iloc[0, 0]:,}".replace(",", " "))
            else:
                st.dataframe(data, hide_index=True, use_container_width=True)
        with st.expander("Voir la requête SQL"):
            st.code(answer.sql, language="sql")

st.divider()
st.caption("Garde-fous : lecture seule, tables Gold uniquement, une requête à la fois, 500 lignes au plus, "
           "aucun accès aux fichiers ni au réseau. Code : github.com/raskel00/pulse")
