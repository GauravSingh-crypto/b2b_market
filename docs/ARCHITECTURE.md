# B2B Data Warehouse Mock Project

## Scope

This project implements a local ETL/ELT data warehouse for a B2B ecommerce platform with three sources:

- B2B platform relational source database: generated SQLite database.
- Web server logs: generated Apache combined log file.
- Marketing leads spreadsheet: generated CSV file.

The target datastore is DuckDB, used as an embedded relational warehouse. It is free, local, fast for analytical SQL, and avoids cloud cost.

## Data Flow

1. `scripts/generate_data.py` creates all source data under `data/raw/`.
2. `scripts/run_etl.py` loads raw data into DuckDB `bronze` tables.
3. The ETL parses logs, validates leads, and writes readable data into `silver`.
4. The ETL builds warehouse dimensions/facts and report tables in `mart`.
5. Audit metadata and bad records are stored in `audit`.

## Warehouse Layers

- `bronze`: raw source-aligned tables inside `warehouse/b2b_mart.duckdb`.
- `silver`: cleaned and parsed data inside `warehouse/b2b_mart.duckdb`.
- `mart`: dimensional tables, facts, and report-ready tables inside `warehouse/b2b_mart.duckdb`.
- `audit`: run status, step status, row counts, errors, and rejected records inside `warehouse/b2b_mart.duckdb`.

## Restartability

Each ETL step writes status to `audit.etl_steps`. To resume a failed run, rerun with the same `--run-id` and `--resume`. Finished steps are skipped and incomplete steps are rerun.

Example:

```bash
python3 scripts/run_etl.py --run-id demo --fail-after-step load_weblogs
python3 scripts/run_etl.py --run-id demo --resume
```

## Error Handling

Bad log rows and invalid marketing lead rows are not allowed to break the pipeline. They are written to `audit.error_records` with source name, key, reason, raw payload, and timestamp.

## Reports

The target mart supports:

- Top 5 most popular devices used by B2B clients.
- Most popular products in the country from which most users log in.
- Monthly B2B sales for the last year.
