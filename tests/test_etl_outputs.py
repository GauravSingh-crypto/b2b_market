import sqlite3
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import duckdb


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from b2b_dw.config import SOURCE_DB, WAREHOUSE_DB


def connect_warehouse_read_only():
    try:
        return duckdb.connect(str(WAREHOUSE_DB), read_only=True)
    except duckdb.IOException as exc:
        if "Could not set lock" not in str(exc):
            raise
        snapshot = Path(tempfile.gettempdir()) / "b2b_mart_test_snapshot.duckdb"
        shutil.copy2(WAREHOUSE_DB, snapshot)
        return duckdb.connect(str(snapshot), read_only=True)


class GeneratedDataTest(unittest.TestCase):
    def test_source_database_has_required_tables(self):
        self.assertTrue(SOURCE_DB.exists(), "Run scripts/generate_data.py before this test.")
        con = sqlite3.connect(SOURCE_DB)
        tables = {
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        con.close()

        self.assertTrue(
            {
                "companies",
                "end_customers",
                "products",
                "company_catalog",
                "orders",
                "order_items",
            }.issubset(tables)
        )

    def test_warehouse_has_report_tables_and_error_records(self):
        self.assertTrue(WAREHOUSE_DB.exists(), "Run scripts/run_etl.py before this test.")
        con = connect_warehouse_read_only()

        for table_name in [
            "mart.report_top_devices",
            "mart.report_popular_products_top_login_country",
            "mart.report_monthly_sales_last_year",
        ]:
            row_count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
            self.assertGreater(row_count, 0)

        error_count = con.execute("SELECT COUNT(*) FROM audit.error_records").fetchone()[0]
        con.close()
        self.assertGreaterEqual(error_count, 1)


if __name__ == "__main__":
    unittest.main()
