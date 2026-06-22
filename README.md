# B2B Ecommerce Data Warehouse

This is a free, local mock project for a B2B ecommerce ETL/ELT data warehouse.

## Stack

- Python 3
- SQLite for generated B2B platform source data
- Apache combined log text file for weblog source data
- CSV for marketing leads source data
- DuckDB for the target warehouse/data mart

## Optional VS Code Extensions

This repository recommends useful free VS Code extensions in `.vscode/extensions.json`:

- SQLTools for SQL/database connections.
- Data Preview for CSV inspection.
- SQLite for browsing the generated SQLite source database.

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python3 scripts/generate_data.py
python3 scripts/run_etl.py --run-id initial_load
python3 scripts/query_reports.py
```

Run the lightweight checks:

```bash
python3 -m unittest discover -s tests
```

Generated runtime files are ignored by Git:

- `data/raw/b2b_source.sqlite`
- `data/raw/webserver.log`
- `data/raw/marketing_leads.csv`
- `warehouse/b2b_mart.duckdb`

## Larger Data Demo

Use larger parameters to demonstrate higher-volume transformations while still staying laptop-friendly:

```bash
python3 scripts/generate_data.py --companies 200 --customers 50000 --products 3000 --orders 250000 --log-rows 1000000 --lead-rows 10000
python3 scripts/run_etl.py --run-id large_demo
```

## Restartability Demo

```bash
python3 scripts/run_etl.py --run-id restart_demo --fail-after-step load_weblogs
python3 scripts/run_etl.py --run-id restart_demo --resume
```

## Project Docs

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for scope, data flow, restartability, and error handling.

## Submission Notes

For the short video, show:

1. Source data generation.
2. ETL execution and audit metadata.
3. Bad records captured in `audit.error_records`.
4. The three report tables.
