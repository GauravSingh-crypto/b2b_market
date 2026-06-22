#!/usr/bin/env python3
import argparse
import csv
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from b2b_dw.config import LEADS_FILE, SOURCE_DB, WAREHOUSE_DB, WEBLOG_FILE


LOG_PATTERN = re.compile(
    r'^(?P<ip>\S+) \S+ (?P<username>\S+) \[(?P<time>[^\]]+)\] "(?P<request>[^"]*)" (?P<status>\d{3}) (?P<bytes>\S+) "(?P<referer>[^"]*)" "(?P<user_agent>[^"]*)"$'
)
SOURCE_TABLES = ["companies", "end_customers", "products", "company_catalog", "orders", "order_items"]


class EtlJob:
    def __init__(self, run_id: str, resume: bool = False, fail_after_step: str = "") -> None:
        self.run_id = run_id
        self.resume = resume
        self.fail_after_step = fail_after_step
        WAREHOUSE_DB.parent.mkdir(parents=True, exist_ok=True)
        self.con = duckdb.connect(str(WAREHOUSE_DB))

    def setup_audit(self) -> None:
        self.con.execute("CREATE SCHEMA IF NOT EXISTS audit")
        self.con.execute(
            """
            CREATE TABLE IF NOT EXISTS audit.etl_runs (
                run_id VARCHAR PRIMARY KEY,
                status VARCHAR,
                started_at TIMESTAMP,
                finished_at TIMESTAMP,
                error_message VARCHAR
            )
            """
        )
        self.con.execute(
            """
            CREATE TABLE IF NOT EXISTS audit.etl_steps (
                run_id VARCHAR,
                step_name VARCHAR,
                status VARCHAR,
                started_at TIMESTAMP,
                finished_at TIMESTAMP,
                row_count BIGINT,
                error_message VARCHAR,
                PRIMARY KEY (run_id, step_name)
            )
            """
        )
        self.con.execute(
            """
            CREATE TABLE IF NOT EXISTS audit.error_records (
                run_id VARCHAR,
                source_name VARCHAR,
                source_key VARCHAR,
                error_reason VARCHAR,
                raw_payload VARCHAR,
                created_at TIMESTAMP
            )
            """
        )
        self.con.execute(
            """
            INSERT OR REPLACE INTO audit.etl_runs
            VALUES (?, 'running', current_timestamp, NULL, NULL)
            """,
            [self.run_id],
        )

    def step_done(self, step_name: str) -> bool:
        if not self.resume:
            return False
        row = self.con.execute(
            "SELECT status FROM audit.etl_steps WHERE run_id = ? AND step_name = ?",
            [self.run_id, step_name],
        ).fetchone()
        return bool(row and row[0] == "finished")

    def run_step(self, step_name: str, fn) -> None:
        if self.step_done(step_name):
            print(f"skip completed step: {step_name}")
            return
        self.con.execute(
            """
            INSERT OR REPLACE INTO audit.etl_steps
            VALUES (?, ?, 'running', current_timestamp, NULL, NULL, NULL)
            """,
            [self.run_id, step_name],
        )
        try:
            row_count = fn()
            self.con.execute(
                """
                INSERT OR REPLACE INTO audit.etl_steps
                VALUES (?, ?, 'finished', (SELECT started_at FROM audit.etl_steps WHERE run_id = ? AND step_name = ?),
                        current_timestamp, ?, NULL)
                """,
                [self.run_id, step_name, self.run_id, step_name, row_count],
            )
            print(f"finished step: {step_name} ({row_count} rows)")
            if self.fail_after_step == step_name:
                raise RuntimeError(f"intentional failure after {step_name}")
        except Exception as exc:
            self.con.execute(
                """
                INSERT OR REPLACE INTO audit.etl_steps
                VALUES (?, ?, 'failed', (SELECT started_at FROM audit.etl_steps WHERE run_id = ? AND step_name = ?),
                        current_timestamp, NULL, ?)
                """,
                [self.run_id, step_name, self.run_id, step_name, str(exc)],
            )
            raise

    def create_schemas(self) -> int:
        for schema in ["bronze", "silver", "mart"]:
            self.con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        return 3

    def load_source_db(self) -> int:
        if not SOURCE_DB.exists():
            raise FileNotFoundError(f"Missing source DB. Run scripts/generate_data.py first: {SOURCE_DB}")
        source = sqlite3.connect(SOURCE_DB)
        total = 0
        for table in SOURCE_TABLES:
            cols = [row[1] for row in source.execute(f"PRAGMA table_info({table})").fetchall()]
            self.con.execute(f"DROP TABLE IF EXISTS bronze.{table}")
            ddl_cols = ", ".join(f"{col} VARCHAR" for col in cols)
            self.con.execute(f"CREATE TABLE bronze.{table} ({ddl_cols}, run_id VARCHAR)")
            placeholders = ", ".join("?" for _ in cols) + ", ?"
            rows = source.execute(f"SELECT * FROM {table}").fetchall()
            self.con.executemany(
                f"INSERT INTO bronze.{table} VALUES ({placeholders})",
                [tuple(str(value) for value in row) + (self.run_id,) for row in rows],
            )
            total += len(rows)
        source.close()
        return total

    def load_weblogs(self) -> int:
        if not WEBLOG_FILE.exists():
            raise FileNotFoundError(f"Missing weblog. Run scripts/generate_data.py first: {WEBLOG_FILE}")
        self.con.execute("DROP TABLE IF EXISTS bronze.web_logs_raw")
        self.con.execute("CREATE TABLE bronze.web_logs_raw (line_number BIGINT, raw_line VARCHAR, run_id VARCHAR)")
        rows = []
        with WEBLOG_FILE.open(encoding="utf-8") as fh:
            for idx, line in enumerate(fh, start=1):
                rows.append((idx, line.rstrip("\n"), self.run_id))
        self.con.executemany("INSERT INTO bronze.web_logs_raw VALUES (?, ?, ?)", rows)
        return len(rows)

    def load_leads(self) -> int:
        if not LEADS_FILE.exists():
            raise FileNotFoundError(f"Missing leads CSV. Run scripts/generate_data.py first: {LEADS_FILE}")
        self.con.execute("DROP TABLE IF EXISTS bronze.marketing_leads_raw")
        self.con.execute(
            """
            CREATE TABLE bronze.marketing_leads_raw (
                lead_id VARCHAR,
                company_name VARCHAR,
                contact_email VARCHAR,
                country_code VARCHAR,
                lead_source VARCHAR,
                created_at VARCHAR,
                run_id VARCHAR
            )
            """
        )
        with LEADS_FILE.open(encoding="utf-8") as fh:
            rows = [tuple(row[col] for col in ["lead_id", "company_name", "contact_email", "country_code", "lead_source", "created_at"]) + (self.run_id,) for row in csv.DictReader(fh)]
        self.con.executemany("INSERT INTO bronze.marketing_leads_raw VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        return len(rows)

    def parse_logs(self) -> int:
        self.con.execute("DROP TABLE IF EXISTS silver.web_logs")
        self.con.execute(
            """
            CREATE TABLE silver.web_logs (
                line_number BIGINT,
                client_ip VARCHAR,
                username VARCHAR,
                request_ts TIMESTAMP,
                user_agent VARCHAR,
                device_type VARCHAR,
                country_code VARCHAR,
                run_id VARCHAR
            )
            """
        )
        valid_rows = []
        error_rows = []
        for line_number, raw_line, _ in self.con.execute("SELECT line_number, raw_line, run_id FROM bronze.web_logs_raw").fetchall():
            match = LOG_PATTERN.match(raw_line)
            if not match:
                error_rows.append((self.run_id, "web_log", str(line_number), "line does not match combined log format", raw_line, datetime.utcnow()))
                continue
            data = match.groupdict()
            try:
                request_ts = datetime.strptime(data["time"], "%d/%b/%Y:%H:%M:%S %z").replace(tzinfo=None)
            except ValueError:
                error_rows.append((self.run_id, "web_log", str(line_number), "invalid request timestamp", raw_line, datetime.utcnow()))
                continue
            user_agent = data["user_agent"]
            if "Mobile" in user_agent or "iPhone" in user_agent or "Android" in user_agent:
                device_type = "mobile"
            elif "iPad" in user_agent:
                device_type = "tablet"
            else:
                device_type = "desktop"
            first_octet = int(data["ip"].split(".")[0]) if data["ip"].split(".")[0].isdigit() else 0
            country_code = ["AR", "BR", "CL", "CO", "MX", "US"][first_octet % 6]
            valid_rows.append((line_number, data["ip"], data["username"], request_ts, user_agent, device_type, country_code, self.run_id))
        if valid_rows:
            self.con.executemany("INSERT INTO silver.web_logs VALUES (?, ?, ?, ?, ?, ?, ?, ?)", valid_rows)
        if error_rows:
            self.con.executemany("INSERT INTO audit.error_records VALUES (?, ?, ?, ?, ?, ?)", error_rows)
        return len(valid_rows)

    def transform_warehouse(self) -> int:
        self.con.execute("DROP TABLE IF EXISTS silver.marketing_leads")
        self.con.execute(
            """
            CREATE TABLE silver.marketing_leads AS
            SELECT
                TRY_CAST(lead_id AS BIGINT) AS lead_id,
                company_name,
                contact_email,
                upper(country_code) AS country_code,
                lead_source,
                TRY_CAST(created_at AS TIMESTAMP) AS created_at,
                run_id
            FROM bronze.marketing_leads_raw
            WHERE TRY_CAST(lead_id AS BIGINT) IS NOT NULL
              AND company_name <> ''
              AND regexp_matches(contact_email, '^[^@]+@[^@]+[.][^@]+$')
              AND TRY_CAST(created_at AS TIMESTAMP) IS NOT NULL
            """
        )
        self.con.execute(
            """
            INSERT INTO audit.error_records
            SELECT run_id, 'marketing_leads', lead_id, 'invalid lead row',
                   concat_ws('|', lead_id, company_name, contact_email, country_code, lead_source, created_at),
                   current_timestamp
            FROM bronze.marketing_leads_raw
            WHERE TRY_CAST(lead_id AS BIGINT) IS NULL
               OR company_name = ''
               OR NOT regexp_matches(contact_email, '^[^@]+@[^@]+[.][^@]+$')
               OR TRY_CAST(created_at AS TIMESTAMP) IS NULL
            """
        )
        self.con.execute(
            """
            CREATE OR REPLACE TABLE mart.dim_company AS
            SELECT CAST(company_id AS BIGINT) AS company_id, cuit, company_name, company_type, country_code,
                   CAST(created_at AS TIMESTAMP) AS created_at
            FROM bronze.companies
            """
        )
        self.con.execute(
            """
            CREATE OR REPLACE TABLE mart.dim_customer AS
            SELECT CAST(customer_id AS BIGINT) AS customer_id, document_number, full_name,
                   CAST(date_of_birth AS DATE) AS date_of_birth, CAST(company_id AS BIGINT) AS company_id
            FROM bronze.end_customers
            """
        )
        self.con.execute(
            """
            CREATE OR REPLACE TABLE mart.dim_product AS
            SELECT CAST(product_id AS BIGINT) AS product_id, CAST(supplier_id AS BIGINT) AS supplier_id,
                   sku, product_name, category, CAST(default_price AS DECIMAL(12,2)) AS default_price
            FROM bronze.products
            """
        )
        self.con.execute(
            """
            CREATE OR REPLACE TABLE mart.fact_order_items AS
            SELECT
                CAST(oi.order_item_id AS BIGINT) AS order_item_id,
                CAST(o.order_id AS BIGINT) AS order_id,
                CAST(o.company_id AS BIGINT) AS company_id,
                CAST(o.customer_id AS BIGINT) AS customer_id,
                CAST(oi.product_id AS BIGINT) AS product_id,
                CAST(o.order_ts AS TIMESTAMP) AS order_ts,
                o.status,
                CAST(oi.quantity AS BIGINT) AS quantity,
                CAST(oi.unit_price AS DECIMAL(12,2)) AS unit_price,
                CAST(oi.quantity AS DECIMAL(12,2)) * CAST(oi.unit_price AS DECIMAL(12,2)) AS gross_sales
            FROM bronze.order_items oi
            JOIN bronze.orders o ON oi.order_id = o.order_id
            WHERE o.status <> 'cancelled'
            """
        )
        return self.con.execute("SELECT COUNT(*) FROM mart.fact_order_items").fetchone()[0]

    def build_reports(self) -> int:
        self.con.execute(
            """
            CREATE OR REPLACE TABLE mart.report_top_devices AS
            SELECT device_type, COUNT(*) AS request_count
            FROM silver.web_logs
            GROUP BY device_type
            ORDER BY request_count DESC
            LIMIT 5
            """
        )
        self.con.execute(
            """
            CREATE OR REPLACE TABLE mart.report_popular_products_top_login_country AS
            WITH top_country AS (
                SELECT country_code
                FROM silver.web_logs
                GROUP BY country_code
                ORDER BY COUNT(*) DESC
                LIMIT 1
            )
            SELECT c.country_code, p.product_id, p.sku, p.product_name, p.category,
                   SUM(f.quantity) AS units_sold, SUM(f.gross_sales) AS gross_sales
            FROM mart.fact_order_items f
            JOIN mart.dim_company c ON f.company_id = c.company_id
            JOIN mart.dim_product p ON f.product_id = p.product_id
            JOIN top_country tc ON c.country_code = tc.country_code
            GROUP BY c.country_code, p.product_id, p.sku, p.product_name, p.category
            ORDER BY units_sold DESC, gross_sales DESC
            LIMIT 10
            """
        )
        self.con.execute(
            """
            CREATE OR REPLACE TABLE mart.report_monthly_sales_last_year AS
            SELECT date_trunc('month', order_ts)::DATE AS sales_month,
                   COUNT(DISTINCT order_id) AS orders,
                   SUM(quantity) AS units_sold,
                   SUM(gross_sales) AS gross_sales
            FROM mart.fact_order_items
            WHERE order_ts >= current_date - INTERVAL 1 YEAR
            GROUP BY 1
            ORDER BY 1
            """
        )
        return 3

    def run(self) -> None:
        self.setup_audit()
        try:
            self.run_step("create_schemas", self.create_schemas)
            self.run_step("load_source_db", self.load_source_db)
            self.run_step("load_weblogs", self.load_weblogs)
            self.run_step("load_leads", self.load_leads)
            self.run_step("parse_logs", self.parse_logs)
            self.run_step("transform_warehouse", self.transform_warehouse)
            self.run_step("build_reports", self.build_reports)
            self.con.execute(
                "UPDATE audit.etl_runs SET status = 'finished', finished_at = current_timestamp WHERE run_id = ?",
                [self.run_id],
            )
        except Exception as exc:
            self.con.execute(
                "UPDATE audit.etl_runs SET status = 'failed', finished_at = current_timestamp, error_message = ? WHERE run_id = ?",
                [str(exc), self.run_id],
            )
            print(f"ETL failed for run_id={self.run_id}: {exc}", file=sys.stderr)
            raise
        finally:
            self.con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run restartable ETL into DuckDB warehouse.")
    parser.add_argument("--run-id", default=datetime.utcnow().strftime("%Y%m%d%H%M%S"))
    parser.add_argument("--resume", action="store_true", help="Skip finished steps for the supplied run id.")
    parser.add_argument("--fail-after-step", default="", help="Testing hook to simulate a failed sub-job.")
    args = parser.parse_args()
    print(f"Starting ETL run_id={args.run_id}")
    EtlJob(args.run_id, resume=args.resume, fail_after_step=args.fail_after_step).run()
    print(f"Warehouse ready: {WAREHOUSE_DB}")


if __name__ == "__main__":
    main()
