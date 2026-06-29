-- Run these after connecting directly to:
-- /Users/gauravsingh/Desktop/toptal/Gaurav-singh-1/warehouse/b2b_mart.duckdb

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
SELECT table_schema, table_name
FROM information_schema.tables
WHERE table_schema IN ('bronze', 'silver', 'mart', 'audit')
ORDER BY table_schema, table_name;

-- Tables by layer.
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'bronze'
ORDER BY table_name;

SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'silver'
ORDER BY table_name;

SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'mart'
ORDER BY table_name;

SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'audit'
ORDER BY table_name;
