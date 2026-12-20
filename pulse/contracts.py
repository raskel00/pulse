"""Chargement et validation des contrats de données.

Un contrat relie les colonnes « natives » d'une entreprise (ses exports CSV)
aux quatre briques communes de Pulse : clients, offres, transactions, retours.
Changer d'industrie revient à écrire un nouveau contrat, sans toucher au code.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

CONTRACTS_DIR = Path(__file__).resolve().parent.parent / "contracts"

# Champs communs attendus pour chaque brique : c'est le modèle canonique.
CANONICAL_SCHEMA: dict[str, list[str]] = {
    "customers": ["customer_id", "customer_name", "city", "segment", "signed_up_at"],
    "offerings": ["offering_id", "offering_name", "category", "unit_price"],
    "transactions": [
        "transaction_id",
        "customer_id",
        "offering_id",
        "transacted_at",
        "quantity",
        "amount",
        "channel",
        "status",
    ],
    "feedback": [
        "feedback_id",
        "transaction_id",
        "customer_id",
        "submitted_at",
        "rating",
        "comment",
    ],
}


class ContractError(ValueError):
    """Le contrat est incomplet ou incohérent."""


@dataclass(frozen=True)
class Entity:
    name: str
    file: str
    primary_key: str
    columns: dict[str, str]  # champ canonique -> colonne native

    @property
    def native_to_canonical(self) -> dict[str, str]:
        return {native: canonical for canonical, native in self.columns.items()}


@dataclass(frozen=True)
class Contract:
    industry: str
    display_name: str
    currency: str
    language: str
    entities: dict[str, Entity]
    # Thème -> phrases qui le décrivent, pour la classification des avis par l'IA.
    feedback_themes: dict[str, list[str]]


def load_contract(industry: str, contracts_dir: Path = CONTRACTS_DIR) -> Contract:
    path = contracts_dir / f"{industry}.yml"
    if not path.exists():
        raise ContractError(f"Aucun contrat pour l'industrie « {industry} » ({path})")
    return parse_contract(yaml.safe_load(path.read_text(encoding="utf-8")))


def parse_contract(raw: dict) -> Contract:
    for key in ("industry", "display_name", "currency", "entities"):
        if key not in raw:
            raise ContractError(f"Clé obligatoire manquante : {key}")

    entities: dict[str, Entity] = {}
    for name, expected in CANONICAL_SCHEMA.items():
        spec = raw["entities"].get(name)
        if spec is None:
            raise ContractError(f"Brique manquante dans le contrat : {name}")
        columns = spec.get("columns", {})
        missing = [field for field in expected if field not in columns]
        if missing:
            raise ContractError(f"{name} : champs non reliés {missing}")
        unknown = [field for field in columns if field not in expected]
        if unknown:
            raise ContractError(f"{name} : champs inconnus {unknown}")
        if spec.get("primary_key") not in expected:
            raise ContractError(f"{name} : clé primaire invalide")
        entities[name] = Entity(
            name=name,
            file=spec["file"],
            primary_key=spec["primary_key"],
            columns=dict(columns),
        )

    return Contract(
        industry=raw["industry"],
        display_name=raw["display_name"],
        currency=raw["currency"],
        language=raw.get("language", "en"),
        entities=entities,
        feedback_themes=_parse_themes(raw.get("feedback_themes") or {}),
    )


def _parse_themes(raw: dict) -> dict[str, list[str]]:
    themes = {}
    for name, phrases in raw.items():
        if not isinstance(phrases, list) or not phrases or not all(isinstance(p, str) for p in phrases):
            raise ContractError(f"Thème « {name} » : il faut une liste de phrases")
        themes[str(name)] = phrases
    if len(themes) == 1:
        raise ContractError("Il faut au moins deux thèmes pour classer les avis")
    return themes


def available_industries(contracts_dir: Path = CONTRACTS_DIR) -> list[str]:
    return sorted(p.stem for p in contracts_dir.glob("*.yml"))
