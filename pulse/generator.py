"""Générateur de données synthétiques quotidiennes, pour n'importe quelle industrie.

Il écrit chaque jour les exports « natifs » d'une entreprise fictive, avec les
noms de colonnes définis par son contrat :

    data/landing/<industrie>/<AAAA-MM-JJ>/<fichier>.csv

Le mode « chaos » injecte volontairement des erreurs (doublons, montants
négatifs, clients inconnus, notes hors échelle) pour prouver que les tests de
qualité les attrapent.
"""
from __future__ import annotations

import csv
import hashlib
import json
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

from faker import Faker

from pulse.contracts import Contract, load_contract
from pulse.profiles import PROFILES

LANDING_DIR = Path(__file__).resolve().parent.parent / "data" / "landing"
# Vraies étiquettes (thème, sentiment) de chaque avis, comme si un humain les avait annotées.
# Elles ne font pas partie des exports de l'entreprise : elles servent à mesurer la précision de l'IA.
LABELS_DIR = Path(__file__).resolve().parent.parent / "data" / "labels"

FILLERS = {
    "fr": {
        "before": ["", "", "", "Bonjour, ", "Franchement, ", "Deuxième commande ici. ", "Bon, "],
        "after": ["", "", "", " Merci.", " Je reviendrai sans doute.", " À voir pour la prochaine fois.", " Voilà."],
    },
    "en": {
        "before": ["", "", "", "Hi, ", "Honestly, ", "Second stay here. ", "Well, "],
        "after": ["", "", "", " Thanks.", " Would come back.", " We'll see next time.", " That's it."],
    },
}
FAKER_LOCALES = {"fr": "fr_FR", "en": "en_GB"}


def _seed(*parts: object) -> int:
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()
    return int(digest[:12], 16)


def _random_moment(rng: random.Random, day: date) -> datetime:
    # Plus d'activité en soirée : on tire l'heure dans une loi triangulaire.
    hour = int(rng.triangular(7, 23, 20))
    return datetime.combine(day, time(hour, rng.randint(0, 59), rng.randint(0, 59)))


def _weighted(rng: random.Random, weights: dict[str, float]) -> str:
    return rng.choices(list(weights), weights=list(weights.values()))[0]


class Generator:
    def __init__(self, industry: str, landing_dir: Path = LANDING_DIR, chaos: bool = False,
                 labels_dir: Path | None = None):
        self.contract: Contract = load_contract(industry)
        self.profile = PROFILES[industry]
        self.industry = industry
        self.root = landing_dir / industry
        self.labels_root = (labels_dir or landing_dir.parent / "labels") / industry
        self.labels: list[dict] = []
        self.chaos = chaos
        self.state_path = self.root / "_state.json"
        self.state = self._load_state()

    # ------------------------------------------------------------------ état
    def _load_state(self) -> dict:
        if self.state_path.exists():
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        prices = {code: price for code, _, _, price in self.profile["offerings"]}
        return {"customers": {}, "prices": prices, "transaction_seq": 0, "feedback_seq": 0, "days": []}

    def _save_state(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")

    # ------------------------------------------------------------ génération
    def generate_day(self, day: date) -> Path:
        if day.isoformat() in self.state["days"]:
            raise ValueError(f"{self.industry} : le {day} a déjà été généré")

        rng = random.Random(_seed(self.industry, day))
        fake = Faker(FAKER_LOCALES.get(self.contract.language, "en_GB"))
        fake.seed_instance(_seed("faker", self.industry, day))
        profile = self.profile

        # Clients : nouveaux inscrits + quelques changements de segment (pour le SCD2).
        customers_today: list[dict] = []
        # Seuls les clients déjà inscrits peuvent changer de segment : un client apparaît
        # au plus une fois par fichier quotidien.
        existing = list(self.state["customers"].values())
        n_new = rng.randint(15, 35) if self.state["customers"] else 400
        for _ in range(n_new):
            customer_id = f"C{len(self.state['customers']) + 1:06d}"
            row = {
                "customer_id": customer_id,
                "customer_name": fake.name(),
                "city": rng.choice(profile["cities"]),
                "segment": profile["segments"][0],
                "signed_up_at": _random_moment(rng, day).isoformat(sep=" "),
            }
            self.state["customers"][customer_id] = row
            customers_today.append(dict(row))

        for row in rng.sample(existing, k=min(len(existing), rng.randint(3, 10))):
            position = profile["segments"].index(row["segment"])
            if position < len(profile["segments"]) - 1:
                row["segment"] = profile["segments"][position + 1]
                customers_today.append(dict(row))

        # Offres : catalogue complet chaque jour, avec de rares changements de prix.
        for code in self.state["prices"]:
            if rng.random() < 0.03:
                self.state["prices"][code] = round(self.state["prices"][code] * rng.uniform(0.9, 1.15))
        offerings = [
            {"offering_id": code, "offering_name": name, "category": category, "unit_price": self.state["prices"][code]}
            for code, name, category, _ in profile["offerings"]
        ]

        # Transactions et avis.
        transactions: list[dict] = []
        feedback: list[dict] = []
        customer_ids = list(self.state["customers"])
        # Les week-ends sont plus actifs.
        low, high = profile["daily_transactions"]
        volume = rng.randint(low, high) * (1.25 if day.weekday() >= 5 else 1)
        for _ in range(int(volume)):
            self.state["transaction_seq"] += 1
            offering = rng.choice(offerings)
            quantity = rng.randint(*profile["quantity_range"])
            status = _weighted(rng, profile["statuses"])
            moment = _random_moment(rng, day)
            transaction = {
                "transaction_id": f"T{self.state['transaction_seq']:08d}",
                "customer_id": rng.choice(customer_ids),
                "offering_id": offering["offering_id"],
                "transacted_at": moment.isoformat(sep=" "),
                "quantity": quantity,
                "amount": round(offering["unit_price"] * quantity * rng.uniform(0.9, 1.0), 2),
                "channel": rng.choice(profile["channels"]),
                "status": status,
            }
            transactions.append(transaction)

            if rng.random() < 0.35:
                feedback.append(self._review(rng, transaction, status, moment))

        if self.chaos:
            self._inject_errors(rng, transactions, feedback)

        out_dir = self.root / day.isoformat()
        self._write(out_dir, "customers", customers_today)
        self._write(out_dir, "offerings", offerings)
        self._write(out_dir, "transactions", transactions)
        self._write(out_dir, "feedback", feedback)
        self._write_labels(day)

        self.state["days"].append(day.isoformat())
        self._save_state()
        return out_dir

    def _review(self, rng: random.Random, transaction: dict, status: str, moment: datetime) -> dict:
        happy_status = status == list(self.profile["statuses"])[0]
        positive = rng.random() < (0.72 if happy_status else 0.15)
        theme = rng.choice(list(self.profile["reviews"]))
        sentence = rng.choice(self.profile["reviews"][theme]["positive" if positive else "negative"])
        fillers = FILLERS.get(self.contract.language, FILLERS["en"])
        before, after = rng.choice(fillers["before"]), rng.choice(fillers["after"])
        if before.endswith(", "):
            sentence = sentence[0].lower() + sentence[1:]
        rating = rng.choice([4, 5, 5]) if positive else rng.choice([1, 1, 2, 3])
        self.state["feedback_seq"] += 1
        feedback_id = f"F{self.state['feedback_seq']:08d}"
        has_comment = rng.random() > 0.08
        if has_comment:
            self.labels.append({"feedback_id": feedback_id, "theme": theme,
                                "sentiment": "positive" if positive else "negative"})
        return {
            "feedback_id": feedback_id,
            "transaction_id": transaction["transaction_id"],
            "customer_id": transaction["customer_id"],
            "submitted_at": (moment + timedelta(hours=rng.randint(1, 30))).isoformat(sep=" "),
            "rating": rating,
            "comment": f"{before}{sentence}{after}" if has_comment else "",
        }

    @staticmethod
    def _inject_errors(rng: random.Random, transactions: list[dict], feedback: list[dict]) -> None:
        for row in rng.sample(transactions, k=3):
            transactions.append(dict(row))  # doublons exacts
        negative = rng.choice(transactions)
        negative["amount"] = -abs(negative["amount"])
        rng.choice(transactions)["customer_id"] = "C999999"  # client inconnu
        if feedback:
            rng.choice(feedback)["rating"] = 7  # note hors échelle

    def _write_labels(self, day: date) -> None:
        self.labels_root.mkdir(parents=True, exist_ok=True)
        with (self.labels_root / f"{day.isoformat()}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["feedback_id", "theme", "sentiment"])
            writer.writeheader()
            writer.writerows(self.labels)
        self.labels = []

    def _write(self, out_dir: Path, entity_name: str, rows: list[dict]) -> None:
        entity = self.contract.entities[entity_name]
        out_dir.mkdir(parents=True, exist_ok=True)
        canonical_fields = list(entity.columns)
        with (out_dir / entity.file).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow([entity.columns[field] for field in canonical_fields])
            for row in rows:
                writer.writerow([row[field] for field in canonical_fields])


def generate_range(industry: str, start: date, end: date, chaos: bool = False,
                   chaos_every: int = 0, landing_dir: Path = LANDING_DIR) -> list[Path]:
    """Génère chaque jour manquant entre start et end.

    Les données ne dépendent que de l'industrie et des dates : relancer depuis la même
    date de début redonne exactement les mêmes fichiers.
    chaos_every=7 injecte des erreurs un jour sur sept (en plus de chaos pour tous les jours).
    """
    generator = Generator(industry, landing_dir=landing_dir, chaos=chaos)
    done = set(generator.state["days"])
    paths = []
    day = start
    while day <= end:
        if day.isoformat() not in done:
            generator.chaos = chaos or bool(chaos_every and day.toordinal() % chaos_every == 0)
            paths.append(generator.generate_day(day))
        day += timedelta(days=1)
    return paths
