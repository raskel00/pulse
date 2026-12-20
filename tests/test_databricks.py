import io
import json
from pathlib import Path

import duckdb

from pulse.databricks import Databricks, publish


class FakeDatabricks:
    """Simule l'API REST : garde les fichiers déposés et compte leurs lignes."""

    def __init__(self):
        self.files, self.statements = {}, []

    def __call__(self, request, timeout):
        path, method = request.full_url.split(".com", 1)[1], request.get_method()
        if path == "/api/2.0/sql/warehouses":
            body = {"warehouses": [{"id": "wh1"}]}
        elif path.startswith("/api/2.0/fs/files"):
            self.files[path.split("/fs/files", 1)[1].split("?")[0]] = request.data
            body = {}
        elif method == "POST":
            statement = json.loads(request.data)["statement"]
            self.statements.append(statement)
            rows = []
            if statement.startswith("SELECT count(*)"):
                name = statement.rsplit("`", 2)[1]
                data = next(v for k, v in self.files.items() if k.endswith(f"/{name}.parquet"))
                rows = [[str(duckdb.connect().execute("select count(*) from read_parquet(?)", [_tmp(data)]).fetchone()[0])]]
            body = {"statement_id": "s", "status": {"state": "SUCCEEDED"}, "result": {"data_array": rows}}
        return io.BytesIO(json.dumps(body).encode())


def _tmp(data, _cache={}):
    path = Path(f"/tmp/pulse-fake-{hash(data)}.parquet")
    path.write_bytes(data)
    return str(path)


def test_publish_creates_delta_tables_and_checks_counts(tmp_path):
    duckdb.sql(f"copy (select range as id from range(7)) to '{tmp_path}/mart_daily_kpis.parquet' (format parquet)")
    fake = FakeDatabricks()
    client = Databricks("dbc-test.cloud.databricks.com", "t", opener=fake)
    summary = publish(tmp_path, client=client)
    assert summary["tables"] == [{"table": "workspace.pulse.mart_daily_kpis", "rows": 7}]
    assert "/Volumes/workspace/pulse/exports/gold/mart_daily_kpis.parquet" in fake.files
    assert any(s.startswith("CREATE OR REPLACE TABLE `workspace`.`pulse`.`mart_daily_kpis`") for s in fake.statements)
    assert "chiffre d\\'affaires" in next(s for s in fake.statements if "mart_daily_kpis` COMMENT" in s)


def test_host_copied_from_browser_is_cleaned():
    client = Databricks("https://dbc-1.cloud.databricks.com/?o=123&intent=SIGN_UP", "t", warehouse_id="w")
    assert client.host == "https://dbc-1.cloud.databricks.com"
    assert Databricks("dbc-2.cloud.databricks.com/", "t", warehouse_id="w").host == "https://dbc-2.cloud.databricks.com"
