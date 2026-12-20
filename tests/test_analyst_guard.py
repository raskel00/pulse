import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "analyst"))
from pulse_analyst.guard import UnsafeQuery, check  # noqa: E402


@pytest.mark.parametrize("sql", [
    "drop table fct_feedback",
    "select 1; drop table fct_feedback",
    "select * from read_csv('/etc/passwd')",
    "select * from information_schema.tables",
    "attach 'x.db'",
    "with t as (select 1) delete from fct_feedback",
])
def test_dangerous_queries_are_refused(sql):
    with pytest.raises(UnsafeQuery):
        check(sql)


def test_safe_query_is_wrapped_with_row_limit():
    safe = check("select channel, count(*) from fct_transactions group by 1;")
    assert safe.endswith("limit 500")
    assert "fct_transactions" in safe


def test_words_inside_strings_are_allowed():
    check("select count(*) from fct_feedback where comment = 'drop by anytime'")
