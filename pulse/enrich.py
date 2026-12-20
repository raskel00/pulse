"""Enrichissement IA des avis clients : sentiment, thème et vecteur de sens.

Le modèle (multilingue, 220 Mo, sur processeur) tourne dans le pipeline :
aucune clé d'API, aucun coût, et les avis ne quittent jamais la machine.

Méthode « zéro exemple » : chaque thème du contrat est décrit par quelques
phrases. L'avis est rangé dans le thème dont la description est la plus proche
par le sens (similarité cosinus des vecteurs). Le sentiment suit la même idée
avec des phrases positives et négatives de référence.

Seuls les avis jamais traités sont envoyés au modèle, et un même texte n'est
vectorisé qu'une fois.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np

from pulse.contracts import available_industries, load_contract
from pulse.ingest import WAREHOUSE_PATH

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_CACHE = Path(os.getenv("PULSE_MODEL_CACHE", Path.home() / ".cache" / "pulse-models"))

# Phrases de référence pour le sentiment, en plusieurs langues : le modèle est multilingue.
SENTIMENT_ANCHORS = {
    "positive": [
        "Très satisfait, excellente expérience, je recommande",
        "Parfait, rapide et de bonne qualité",
        "Great experience, very happy, highly recommend",
        "Excellent service, everything was perfect",
    ],
    "negative": [
        "Très déçu, mauvaise expérience, je ne recommande pas",
        "Problème, retard, produit cassé, aucune réponse",
        "Terrible experience, very disappointed, would not recommend",
        "Rude, dirty, overpriced and noisy",
    ],
}
# En dessous de cet écart entre les deux pôles, l'avis est jugé neutre.
NEUTRAL_MARGIN = 0.02


class Embedder:
    def __init__(self):
        from fastembed import TextEmbedding  # import tardif : seul ce module en a besoin

        self.model = TextEmbedding(MODEL_NAME, cache_dir=str(MODEL_CACHE))

    def __call__(self, texts: list[str]) -> np.ndarray:
        vectors = np.array(list(self.model.embed(texts, batch_size=64)), dtype=np.float32)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def prototypes(embed: Embedder, groups: dict[str, list[str]]) -> tuple[list[str], np.ndarray]:
    """Un vecteur moyen par groupe de phrases (thème ou pôle de sentiment)."""
    names = list(groups)
    centres = np.stack([embed(groups[name]).mean(axis=0) for name in names])
    return names, centres / np.linalg.norm(centres, axis=1, keepdims=True)


def classify(vectors: np.ndarray, theme_names, theme_centres, sentiment_centres) -> list[dict]:
    theme_scores = vectors @ theme_centres.T
    polarity = vectors @ sentiment_centres.T  # colonnes : positif, négatif
    results = []
    for i in range(len(vectors)):
        best = int(theme_scores[i].argmax())
        margin = float(polarity[i, 0] - polarity[i, 1])
        sentiment = "neutral" if abs(margin) < NEUTRAL_MARGIN else ("positive" if margin > 0 else "negative")
        results.append({
            "theme": theme_names[best],
            "theme_confidence": float(theme_scores[i, best]),
            "sentiment": sentiment,
            "sentiment_score": round(margin, 4),
        })
    return results


def run_enrichment(database: str | None = None) -> dict[str, int]:
    database = database or os.getenv("PULSE_WAREHOUSE", str(WAREHOUSE_PATH))
    con = duckdb.connect(database)
    con.execute("create schema if not exists ai")
    con.execute("""
        create table if not exists ai.feedback_enrichment (
            feedback_key varchar primary key,
            industry varchar,
            theme varchar,
            theme_confidence double,
            sentiment varchar,
            sentiment_score double,
            embedding float[384],
            model varchar,
            enriched_at timestamp
        )
    """)

    embed = None
    counts = {}
    for industry in available_industries():
        contract = load_contract(industry)
        if not contract.feedback_themes:
            continue
        pending = con.execute("""
            select f.feedback_key, f.comment
            from silver.stg_feedback f
            anti join ai.feedback_enrichment e using (feedback_key)
            where f.industry = ? and f.comment is not null
        """, [industry]).fetchall()
        counts[industry] = len(pending)
        if not pending:
            continue

        embed = embed or Embedder()
        theme_names, theme_centres = prototypes(embed, contract.feedback_themes)
        _, sentiment_centres = prototypes(embed, SENTIMENT_ANCHORS)

        unique_texts = sorted({comment for _, comment in pending})
        vectors = embed(unique_texts)
        by_text = dict(zip(unique_texts, zip(vectors, classify(vectors, theme_names, theme_centres, sentiment_centres))))

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = []
        for key, comment in pending:
            vector, result = by_text[comment]
            rows.append((key, industry, result["theme"], result["theme_confidence"], result["sentiment"],
                         result["sentiment_score"], vector.tolist(), MODEL_NAME, now))
        con.executemany("insert into ai.feedback_enrichment values (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.close()
    return counts
