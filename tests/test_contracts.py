import pytest

from pulse.contracts import ContractError, available_industries, load_contract, parse_contract


def test_every_contract_is_valid():
    industries = available_industries()
    assert {"ecommerce", "hospitality"} <= set(industries)
    for industry in industries:
        contract = load_contract(industry)
        assert set(contract.entities) == {"customers", "offerings", "transactions", "feedback"}


def test_missing_field_is_rejected():
    raw = {
        "industry": "x", "display_name": "X", "currency": "EUR",
        "entities": {"customers": {"file": "c.csv", "primary_key": "customer_id", "columns": {"customer_id": "id"}}},
    }
    with pytest.raises(ContractError, match="champs non reliés"):
        parse_contract(raw)
