"""Profils métier utilisés par le générateur de données synthétiques.

Chaque profil décrit à quoi ressemble l'activité d'un secteur : offres, prix,
canaux, segments de clients et modèles d'avis par thème et par sentiment.
Les données produites sont 100 % synthétiques : aucune licence tierce.
"""
from __future__ import annotations

PROFILES: dict[str, dict] = {
    "ecommerce": {
        "cities": ["Lagos", "Abuja", "Ibadan", "Port Harcourt", "Kano", "Benin City", "Enugu"],
        "segments": ["Nouveau", "Régulier", "Fidèle", "VIP"],
        "channels": ["Site web", "Appli mobile", "WhatsApp", "Marketplace"],
        "statuses": {"Livrée": 0.86, "Annulée": 0.06, "Retournée": 0.05, "En cours": 0.03},
        "quantity_range": (1, 4),
        "daily_transactions": (120, 220),
        "offerings": [
            ("SKU-001", "Smartphone Tecno Spark", "Électronique", 145000),
            ("SKU-002", "Écouteurs sans fil", "Électronique", 18500),
            ("SKU-003", "Power bank 20 000 mAh", "Électronique", 22000),
            ("SKU-004", "Robe Ankara", "Mode", 27000),
            ("SKU-005", "Baskets running", "Mode", 39000),
            ("SKU-006", "Sac à main cuir", "Mode", 31000),
            ("SKU-007", "Mixeur 1,5 L", "Maison", 34000),
            ("SKU-008", "Ventilateur rechargeable", "Maison", 41000),
            ("SKU-009", "Riz 25 kg", "Épicerie", 52000),
            ("SKU-010", "Huile végétale 5 L", "Épicerie", 14500),
            ("SKU-011", "Crème hydratante", "Beauté", 9500),
            ("SKU-012", "Parfum 100 ml", "Beauté", 28000),
        ],
        "reviews": {
            "Livraison": {
                "positive": [
                    "Livraison rapide, reçu en deux jours.",
                    "Le livreur était ponctuel et très poli.",
                    "Colis arrivé plus tôt que prévu, top.",
                ],
                "negative": [
                    "Livraison en retard d'une semaine, aucune nouvelle.",
                    "Le livreur n'est jamais venu, j'ai dû relancer trois fois.",
                    "Colis abîmé à l'arrivée.",
                ],
            },
            "Qualité produit": {
                "positive": [
                    "Produit conforme à la description, très bonne qualité.",
                    "Excellent rapport qualité, je recommande.",
                ],
                "negative": [
                    "Le produit ne correspond pas aux photos.",
                    "Tombé en panne au bout de dix jours.",
                    "Qualité décevante pour ce prix.",
                ],
            },
            "Prix": {
                "positive": ["Moins cher qu'au marché, bonne affaire.", "Prix correct avec la promo."],
                "negative": ["Trop cher par rapport à la concurrence.", "Frais de livraison exagérés."],
            },
            "Service client": {
                "positive": [
                    "Le service client a réglé mon problème en une heure.",
                    "Réponse rapide sur WhatsApp, merci.",
                ],
                "negative": [
                    "Impossible de joindre le service client.",
                    "Remboursement toujours pas reçu après trois semaines.",
                ],
            },
        },
    },
    "hospitality": {
        "cities": ["Paris", "Lyon", "London", "Berlin", "Madrid", "Lagos", "Accra", "Dakar"],
        "segments": ["Standard", "Silver", "Gold", "Platinum"],
        "channels": ["Direct website", "Booking platform", "Travel agent", "Phone"],
        "statuses": {"Checked out": 0.84, "Cancelled": 0.11, "No show": 0.05},
        "quantity_range": (1, 6),
        "daily_transactions": (60, 120),
        "offerings": [
            ("STD-CTR", "Standard room", "Pulse Hotel City Centre", 110),
            ("DLX-CTR", "Deluxe room", "Pulse Hotel City Centre", 165),
            ("STE-CTR", "Junior suite", "Pulse Hotel City Centre", 260),
            ("STD-AIR", "Standard room", "Pulse Hotel Airport", 89),
            ("FAM-AIR", "Family room", "Pulse Hotel Airport", 135),
            ("STD-BCH", "Sea view room", "Pulse Resort Beach", 180),
            ("VIL-BCH", "Private villa", "Pulse Resort Beach", 420),
        ],
        "reviews": {
            "Cleanliness": {
                "positive": ["Spotless room and fresh towels every day.", "Very clean, smelled great."],
                "negative": ["Dirty bathroom and hair on the sheets.", "Room was dusty and smelled of smoke."],
            },
            "Staff": {
                "positive": [
                    "The reception team was warm and helpful.",
                    "Staff went above and beyond for our anniversary.",
                ],
                "negative": ["Rude front desk staff at check-in.", "Waited 40 minutes for someone to help us."],
            },
            "Location": {
                "positive": ["Perfect location, walking distance to everything.", "Great view and quiet area."],
                "negative": ["Far from everything, taxis were expensive.", "Noisy street all night."],
            },
            "Value": {
                "positive": ["Great value for money.", "Breakfast included made it worth it."],
                "negative": ["Overpriced for what you get.", "Hidden fees at checkout."],
            },
        },
    },
}
