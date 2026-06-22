-- Run these after connecting VS Code/SQLTools to warehouse/b2b_mart.duckdb.

-- 1. Most popular used devices for B2B clients.
SELECT *
FROM mart.report_top_devices;

-- 2. Most popular products in the country from which most users log in.
SELECT *
FROM mart.report_popular_products_top_login_country;

-- 3. All B2B platform sales monthly for the last year.
SELECT *
FROM mart.report_monthly_sales_last_year;

-- ETL metadata: start, finish, failed/running/finished status, row counts.
SELECT *
FROM audit.etl_steps
ORDER BY started_at;

-- Erroneous source records captured by the ETL.
SELECT *
FROM audit.error_records;

-- Useful table list.
SHOW TABLES FROM bronze;
SHOW TABLES FROM silver;
SHOW TABLES FROM mart;
SHOW TABLES FROM audit;
