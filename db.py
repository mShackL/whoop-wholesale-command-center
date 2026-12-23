"""Load the CSVs into DuckDB and run the queries in /sql."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).parent
TABLES = ["dim_partner", "dim_product", "sku_alias", "promo_calendar", "site_sales",
          "raw_pos", "raw_inventory", "raw_shipments"]


def connect():
    con = duckdb.connect()
    for table in TABLES:
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM read_csv_auto('{ROOT / 'data' / table}.csv')")
    con.execute(sql_text("stg_pos"))
    return con


def sql_text(name):
    return (ROOT / "sql" / f"{name}.sql").read_text()


def run(con, name, **params):
    """Run sql/<name>.sql with named parameters and return a DataFrame."""
    return con.cursor().execute(sql_text(name), params or None).df()
