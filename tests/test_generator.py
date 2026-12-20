import csv
from datetime import date

from pulse.contracts import load_contract
from pulse.generator import generate_range


def _read(path):
    with path.open(encoding="utf-8") as handle:
        return list(csv.reader(handle))


def test_files_use_native_column_names(tmp_path):
    [day_dir] = generate_range("hospitality", date(2026, 1, 1), date(2026, 1, 1), landing_dir=tmp_path)
    contract = load_contract("hospitality")
    header = _read(day_dir / "bookings.csv")[0]
    assert header == list(contract.entities["transactions"].columns.values())


def test_generation_is_deterministic(tmp_path):
    first = generate_range("ecommerce", date(2026, 1, 1), date(2026, 1, 3), landing_dir=tmp_path / "a")
    second = generate_range("ecommerce", date(2026, 1, 1), date(2026, 1, 3), landing_dir=tmp_path / "b")
    for a, b in zip(first, second):
        assert _read(a / "commandes.csv") == _read(b / "commandes.csv")


def test_rerun_skips_days_already_generated(tmp_path):
    generate_range("ecommerce", date(2026, 1, 1), date(2026, 1, 2), landing_dir=tmp_path)
    assert generate_range("ecommerce", date(2026, 1, 1), date(2026, 1, 3), landing_dir=tmp_path) == [
        tmp_path / "ecommerce" / "2026-01-03"
    ]


def test_chaos_injects_bad_rows(tmp_path):
    [day_dir] = generate_range("ecommerce", date(2026, 1, 1), date(2026, 1, 1), chaos=True, landing_dir=tmp_path)
    rows = _read(day_dir / "commandes.csv")[1:]
    assert any(float(r[5]) < 0 for r in rows)
    assert any(r[1] == "C999999" for r in rows)
