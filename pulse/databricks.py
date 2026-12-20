"""Publication des tables Gold dans Databricks (Free Edition) : tables Delta dans Unity Catalog.

Chaque nuit, après les tests, les fichiers Parquet Gold sont déposés dans un volume Unity Catalog
puis transformés en tables Delta par l'entrepôt SQL serverless. Seules les API REST officielles
sont utilisées (Files API et SQL Statement Execution API), sans dépendance supplémentaire.

    DATABRICKS_HOST=https://dbc-xxxx.cloud.databricks.com DATABRICKS_TOKEN=... python -m pulse publish
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DESCRIPTIONS = {
    "fct_transactions": "Une ligne par transaction validée (commande ou réservation), toutes industries.",
    "fct_feedback": "Une ligne par avis client, avec le thème et le sentiment lus par l'IA.",
    "dim_customers": "Clients, historisés en SCD2 (une ligne par version, is_current pour l'état actuel).",
    "dim_offerings": "Produits, chambres ou offres, historisés en SCD2.",
    "mart_daily_kpis": "Indicateurs quotidiens par industrie : chiffre d'affaires, transactions, notes.",
    "mart_feedback_themes": "Avis positifs et négatifs par thème et par jour.",
}


class DatabricksError(RuntimeError):
    pass


class Databricks:
    def __init__(self, host: str, token: str, warehouse_id: str | None = None, opener=urllib.request.urlopen):
        # Tolère une adresse copiée depuis le navigateur (avec chemin, ?o=… ou paramètres de connexion).
        host = host.strip()
        parsed = urllib.parse.urlparse(host if "://" in host else "https://" + host)
        self.host = "https://" + parsed.netloc
        self.token = token
        self._open = opener
        self.warehouse_id = warehouse_id or self._find_warehouse()

    def _request(self, method: str, path: str, body: bytes | None = None, content_type: str = "application/json") -> dict:
        request = urllib.request.Request(self.host + path, data=body, method=method,
                                         headers={"Authorization": f"Bearer {self.token}", "Content-Type": content_type})
        for attempt in range(4):
            try:
                with self._open(request, timeout=120) as response:  # noqa: S310 (hôte https configuré)
                    raw = response.read()
                return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as error:
                detail = error.read().decode(errors="replace")[:300]
                if error.code in (429, 500, 502, 503) and attempt < 3:
                    time.sleep(5 * (attempt + 1))
                    continue
                raise DatabricksError(f"{method} {path} : HTTP {error.code} {detail}") from error
        raise DatabricksError(f"{method} {path} : pas de réponse")

    def _find_warehouse(self) -> str:
        warehouses = self._request("GET", "/api/2.0/sql/warehouses").get("warehouses", [])
        if not warehouses:
            raise DatabricksError("Aucun entrepôt SQL dans cet espace Databricks.")
        return warehouses[0]["id"]

    def sql(self, statement: str) -> list[list]:
        """Exécute une requête sur l'entrepôt serverless (qui démarre au besoin) et renvoie les lignes."""
        body = json.dumps({"warehouse_id": self.warehouse_id, "statement": statement,
                           "wait_timeout": "50s", "on_wait_timeout": "CONTINUE"}).encode()
        result = self._request("POST", "/api/2.0/sql/statements", body)
        deadline = time.time() + 600
        while result.get("status", {}).get("state") in ("PENDING", "RUNNING"):
            if time.time() > deadline:
                raise DatabricksError(f"Requête trop longue : {statement[:80]}")
            time.sleep(3)
            result = self._request("GET", f"/api/2.0/sql/statements/{result['statement_id']}")
        status = result.get("status", {})
        if status.get("state") != "SUCCEEDED":
            message = status.get("error", {}).get("message", status.get("state"))
            raise DatabricksError(f"{message} ({statement[:80]})")
        return result.get("result", {}).get("data_array", []) or []

    def upload(self, local: Path, volume_path: str) -> None:
        quoted = urllib.parse.quote(volume_path)
        self._request("PUT", f"/api/2.0/fs/files{quoted}?overwrite=true", local.read_bytes(), "application/octet-stream")


def publish(gold_dir: Path, *, catalog: str | None = None, schema: str = "pulse", client: Databricks | None = None) -> dict:
    """Recrée chaque table Gold en table Delta et vérifie que le nombre de lignes correspond."""
    import duckdb

    catalog = catalog or os.getenv("PULSE_DATABRICKS_CATALOG", "workspace")
    client = client or Databricks(os.environ["DATABRICKS_HOST"], os.environ["DATABRICKS_TOKEN"],
                                  os.getenv("DATABRICKS_WAREHOUSE_ID"))
    target = f"`{catalog}`.`{schema}`"
    client.sql(f"CREATE SCHEMA IF NOT EXISTS {target} COMMENT 'Pulse : tables Gold publiées chaque nuit par GitHub Actions'")
    client.sql(f"CREATE VOLUME IF NOT EXISTS {target}.`exports` COMMENT 'Fichiers Parquet Gold déposés par le pipeline'")
    tables = []
    for file in sorted(gold_dir.glob("*.parquet")):
        name = file.stem
        expected = duckdb.sql(f"select count(*) from read_parquet('{file}')").fetchall()[0][0]
        volume_path = f"/Volumes/{catalog}/{schema}/exports/gold/{name}.parquet"
        client.upload(file, volume_path)
        client.sql(f"CREATE OR REPLACE TABLE {target}.`{name}` "
                   f"COMMENT '{DESCRIPTIONS.get(name, 'Table Gold de Pulse').replace(chr(39), chr(92) + chr(39))}' "
                   f"AS SELECT * FROM read_files('{volume_path}', format => 'parquet')")
        rows = int(client.sql(f"SELECT count(*) FROM {target}.`{name}`")[0][0])
        if rows != expected:
            raise DatabricksError(f"{name} : {rows} lignes dans Databricks, {expected} attendues")
        tables.append({"table": f"{catalog}.{schema}.{name}", "rows": rows})
        print(f"  {catalog}.{schema}.{name} : {rows} lignes (Delta)")
    return {"platform": "Databricks", "format": "Delta Lake", "catalog": "Unity Catalog",
            "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tables": tables}
