#!/usr/bin/env python3
import shutil
import sys
import tempfile
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from b2b_dw.config import WAREHOUSE_DB


REPORTS = {
    "Top devices": "SELECT * FROM mart.report_top_devices",
    "Popular products in top login country": "SELECT * FROM mart.report_popular_products_top_login_country",
    "Monthly sales last year": "SELECT * FROM mart.report_monthly_sales_last_year",
    "Latest ETL metadata": "SELECT * FROM audit.etl_steps ORDER BY started_at",
    "Erroneous records": "SELECT source_name, error_reason, COUNT(*) AS records FROM audit.error_records GROUP BY 1, 2",
}


def main() -> None:
    try:
        con = duckdb.connect(str(WAREHOUSE_DB), read_only=True)
    except duckdb.IOException as exc:
        if "Could not set lock" not in str(exc):
            raise
        snapshot = Path(tempfile.gettempdir()) / "b2b_mart_snapshot.duckdb"
        shutil.copy2(WAREHOUSE_DB, snapshot)
        print(f"Warehouse is locked by another app. Reading snapshot: {snapshot}")
        con = duckdb.connect(str(snapshot), read_only=True)
    for title, query in REPORTS.items():
        print(f"\n## {title}")
        result = con.execute(query)
        columns = [desc[0] for desc in result.description]
        rows = result.fetchall()
        print(" | ".join(columns))
        for row in rows:
            print(" | ".join(str(value) for value in row))
    con.close()


if __name__ == "__main__":
    main()
