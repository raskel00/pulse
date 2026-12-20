# Pulse · Analyste IA

Une question en français ou en anglais devient une requête SQL DuckDB, vérifiée puis exécutée
sur les tables Gold de [Pulse](https://github.com/raskel00/pulse).

- **Garde-fous** ([`guard.py`](pulse_analyst/guard.py)) : lecture seule, une requête, tables autorisées, 500 lignes au plus.
- **Bac à sable** ([`warehouse.py`](pulse_analyst/warehouse.py)) : base en mémoire, accès aux fichiers et au réseau coupé après chargement.
- **Auto-correction** : si la requête échoue, l'erreur est renvoyée une fois au modèle.
- **Évaluation** ([`evaluate.py`](evaluate.py)) : 30 questions avec réponse de référence, exactitude publiée sur le tableau de bord.

Modèle : API Gemini (offre gratuite), clé fournie par le secret `GEMINI_API_KEY`.

## Hébergement gratuit

L'appli est publiée sur [Streamlit Community Cloud](https://share.streamlit.io) depuis ce dépôt :
fichier principal `analyst/app.py`, secret `GEMINI_API_KEY = "..."` dans les réglages de l'appli.
Le [`Dockerfile`](Dockerfile) permet aussi de l'héberger ailleurs.
