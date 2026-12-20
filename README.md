# Pulse

**Français** · [English](README.en.md)

**Les ventes et les avis clients de n'importe quelle entreprise, transformés chaque jour en indicateurs fiables, avec 0 € d'infrastructure.**

Pulse est une plateforme de données de bout en bout : ingestion, entrepôt, modélisation en couches Bronze, Silver et Gold, tests de qualité, historisation SCD2, orchestration et tableau de bord public. Elle ne dépend d'aucune industrie : un fichier de contrat YAML relie les exports d'une entreprise au modèle commun, sans toucher au code.

> **Démo en ligne : [raskel00.github.io/pulse](https://raskel00.github.io/pulse/)** (mise à jour chaque nuit) · Industries de démonstration : e-commerce (Lagos, NGN) et hôtellerie (Europe, EUR)

## Ce que montre le projet

| Compétence | Où la voir |
| --- | --- |
| Ingestion idempotente | [`pulse/ingest.py`](pulse/ingest.py) : dlt garde en mémoire les lots déjà chargés, un relancement ne crée aucun doublon |
| Contrats de données | [`contracts/`](contracts/) et [`pulse/contracts.py`](pulse/contracts.py) : un fichier mal formé est refusé à l'entrée |
| Modélisation en médaillon | [`transform/models/`](transform/models/) : Silver typé et dédoublonné, Gold en faits et dimensions |
| Modèles incrémentaux | [`fct_transactions`](transform/models/gold/fct_transactions.sql), [`fct_feedback`](transform/models/gold/fct_feedback.sql) |
| SCD2 reconstructible | [`macros/scd2.sql`](transform/macros/scd2.sql) : historique rebâti depuis le journal Bronze, donc idempotent même sur un rechargement complet |
| IA appliquée et évaluée | [`pulse/enrich.py`](pulse/enrich.py) : un modèle multilingue gratuit lit chaque avis (thème, sentiment), sans clé d'API ni envoi de données. [`pulse/evaluate.py`](pulse/evaluate.py) mesure sa précision et bloque le pipeline sous 80 % |
| Qualité des données | 31 tests dbt, une table [`quarantine`](transform/models/silver/quarantine.sql) qui garde chaque ligne rejetée avec sa raison |
| Entrepôt cloud et alertes | [`pulse/databricks.py`](pulse/databricks.py) publie les tables Gold en tables Delta dans Databricks (Unity Catalog) ; un échec ouvre un ticket GitHub, refermé automatiquement au passage suivant réussi |
| Tests et CI/CD | [`tests/`](tests/) et [`.github/workflows/pipeline.yml`](.github/workflows/pipeline.yml) : tout le pipeline tourne à chaque modification et chaque nuit |
| Restitution | [`dashboard/`](dashboard/) : site statique, publié gratuitement, qui ne s'endort jamais |

## Architecture

```
Exports CSV « natifs »      Contrat YAML                  DuckDB                                              GitHub Pages
(générés chaque jour)  ──►  renommage + contrôle ──►  Bronze ──► Silver ──► IA ──► Gold ──► export JSON ──►  tableau de bord
                                                  dlt          dbt : typage,   thème et   faits, SCD2,
                                                               quarantaine     sentiment  incrémental
Orchestration : GitHub Actions, chaque nuit à 5 h 30 (heure de Lagos)
```

## Une seule base de code, n'importe quelle industrie

Toutes les entreprises ont quatre briques : des **clients**, des **offres** (produits, chambres, abonnements…), des **transactions** et des **retours clients**. Le contrat dit quelle colonne native devient quel champ commun :

```yaml
# contracts/hospitality.yml (extrait)
transactions:
  file: bookings.csv
  columns:
    transaction_id: booking_ref
    transacted_at: booked_at
    amount: total_price
```

Le contrat décrit aussi les **thèmes des avis** en quelques phrases (par exemple « Livraison » ou « Staff ») : l'IA range chaque avis dans le thème le plus proche par le sens, quelle que soit la langue.

Ajouter la banque, les télécoms ou la santé revient à écrire un nouveau contrat.

## Données

Les données sont **100 % synthétiques**, générées par [`pulse/generator.py`](pulse/generator.py) : pas de licence tierce, et un flux réellement quotidien. La génération est déterministe (mêmes dates, mêmes fichiers). Un jour sur sept, des erreurs sont injectées volontairement (doublons, montants négatifs, clients inconnus, notes hors échelle) pour prouver que les contrôles les arrêtent.

## L'IA, et sa précision

| Industrie | Avis évalués | Thème correct | Sentiment correct |
| --- | --- | --- | --- |
| E-commerce (français) | 8 198 | 84,5 % | 93,7 % |
| Hôtellerie (anglais) | 4 331 | 99,8 % | 94,0 % |

Le générateur connaît le vrai thème et le vrai sentiment de chaque avis, comme une annotation humaine. Ces chiffres sont recalculés à chaque passage. Limite honnête : les avis sont synthétiques et les descriptions de thèmes ont été ajustées sur ces mêmes avis, donc de vrais avis demanderaient un jeu d'évaluation séparé.

## Lancer le projet en local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m pulse generate --days 120 --chaos-every 7   # historique de 120 jours
python -m pulse ingest                                # landing -> Bronze
python -m pulse transform                             # dbt build : Silver, Gold, tests
python -m pulse export                                # Gold -> dashboard/data/pulse.json

python -m http.server -d dashboard 8000               # http://localhost:8000
```

Le run quotidien complet : `python -m pulse daily`.

## Feuille de route

- [x] Étape 1 : socle (génération, ingestion, dbt, tests, tableau de bord, CI)
- [x] Étape 2 : entrepôt en ligne **Databricks** (tables Gold publiées chaque nuit en tables Delta dans Unity Catalog, nombre de lignes vérifié : [`pulse/databricks.py`](pulse/databricks.py)) et **alerte** en cas d'échec (ticket GitHub ouvert, puis fermé tout seul au retour au vert)
- [x] Étape 3a : IA sur les avis (thème, sentiment, précision mesurée)
- [x] Étape 3b : analyste qui répond aux questions en français ([`analyst/`](analyst/), text-to-SQL avec garde-fous, en ligne sur [pulse-analyst.streamlit.app](https://pulse-analyst.streamlit.app)) : **30 questions justes sur 30** à la dernière mesure, refaite chaque dimanche
- [x] Étape 4a : **« Vos données »** : un visiteur dépose l'export CSV de ses ventes et obtient son tableau de bord ; colonnes, séparateur, dates et nombres détectés automatiquement, tout reste dans le navigateur ([essayer](https://raskel00.github.io/pulse/#ecommerce/import/30))
- [ ] Étape 4b : page d'accueil, vidéo de démo

## Stack

Python · dlt · DuckDB · dbt-core · Databricks (Delta Lake, Unity Catalog) · fastembed (IA locale) · Gemini · Streamlit · GitHub Actions · HTML/SVG statique. Tout est gratuit et open source.
