import numpy as np

from pulse.contracts import load_contract
from pulse.enrich import classify


def test_every_contract_defines_themes():
    for industry in ("ecommerce", "hospitality"):
        assert len(load_contract(industry).feedback_themes) >= 2


def test_classify_picks_closest_theme_and_polarity():
    themes = np.eye(3)[:2]                       # thème A = axe 0, thème B = axe 1
    sentiment = np.array([[0, 0, 1.0], [0, 0, -1.0]])  # positif = +axe 2, négatif = -axe 2
    vectors = np.array([[0.9, 0.1, 0.4], [0.1, 0.9, -0.4], [0.1, 0.9, 0.0]])
    results = classify(vectors, ["A", "B"], themes, sentiment)
    assert [r["theme"] for r in results] == ["A", "B", "B"]
    assert [r["sentiment"] for r in results] == ["positive", "negative", "neutral"]
