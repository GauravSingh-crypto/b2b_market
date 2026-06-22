#!/usr/bin/env python3
import argparse
import csv
import random
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from b2b_dw.config import LEADS_FILE, RAW_DIR, SOURCE_DB, WEBLOG_FILE


COUNTRIES = [
    ("AR", "Argentina"),
    ("BR", "Brazil"),
    ("CL", "Chile"),
    ("CO", "Colombia"),
    ("MX", "Mexico"),
    ("US", "United States"),
]
USER_AGENTS = [
    ("desktop", "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 Chrome/125.0 Safari/537.36"),
    ("desktop", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Edge/125.0 Safari/537.36"),
    ("mobile", "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1"),
    ("mobile", "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/125.0 Mobile Safari/537.36"),
    ("tablet", "Mozilla/5.0 (iPad; CPU OS 17_5 like Mac OS X) AppleWebKit/605.1.15 Version/17.5 Mobile/15E148 Safari/604.1"),
]
PRODUCT_CATEGORIES = ["Office", "Hardware", "Safety", "Packaging", "Cleaning", "Food Service"]


def reset_file(path: Path) -> None:
    if path.exists():
        path.unlink()


def create_source_db(seed: int, companies: int, customers: int, products: int, orders: int) -> None:
    random.seed(seed)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    reset_file(SOURCE_DB)
    con = sqlite3.connect(SOURCE_DB)
    cur = con.cursor()
    cur.executescript(
        """
        PRAGMA foreign_keys = ON;

        CREATE TABLE companies (
            company_id INTEGER PRIMARY KEY,
            cuit TEXT NOT NULL UNIQUE,
            company_name TEXT NOT NULL,
            company_type TEXT NOT NULL CHECK (company_type IN ('buyer', 'supplier')),
            country_code TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE end_customers (
            customer_id INTEGER PRIMARY KEY,
            document_number TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            date_of_birth TEXT NOT NULL,
            company_id INTEGER NOT NULL REFERENCES companies(company_id)
        );

        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY,
            supplier_id INTEGER NOT NULL REFERENCES companies(company_id),
            sku TEXT NOT NULL UNIQUE,
            product_name TEXT NOT NULL,
            category TEXT NOT NULL,
            default_price REAL NOT NULL
        );

        CREATE TABLE company_catalog (
            company_id INTEGER NOT NULL REFERENCES companies(company_id),
            product_id INTEGER NOT NULL REFERENCES products(product_id),
            catalog_price REAL NOT NULL,
            active_flag INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (company_id, product_id)
        );

        CREATE TABLE orders (
            order_id INTEGER PRIMARY KEY,
            company_id INTEGER NOT NULL REFERENCES companies(company_id),
            customer_id INTEGER NOT NULL REFERENCES end_customers(customer_id),
            order_ts TEXT NOT NULL,
            status TEXT NOT NULL
        );

        CREATE TABLE order_items (
            order_item_id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL REFERENCES orders(order_id),
            product_id INTEGER NOT NULL REFERENCES products(product_id),
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL
        );
        """
    )

    supplier_count = max(5, companies // 4)
    buyer_count = companies
    now = datetime.utcnow()

    company_rows = []
    for idx in range(1, buyer_count + supplier_count + 1):
        company_type = "supplier" if idx <= supplier_count else "buyer"
        country_code, country = random.choice(COUNTRIES)
        company_rows.append(
            (
                idx,
                f"{20 + idx % 10}-{10000000 + idx}-{idx % 9}",
                f"{country} {company_type.title()} {idx:03d}",
                company_type,
                country_code,
                (now - timedelta(days=random.randint(30, 1200))).isoformat(timespec="seconds"),
            )
        )
    cur.executemany("INSERT INTO companies VALUES (?, ?, ?, ?, ?, ?)", company_rows)

    product_rows = []
    for product_id in range(1, products + 1):
        supplier_id = random.randint(1, supplier_count)
        category = random.choice(PRODUCT_CATEGORIES)
        product_rows.append(
            (
                product_id,
                supplier_id,
                f"SKU-{product_id:06d}",
                f"{category} Product {product_id:05d}",
                category,
                round(random.uniform(8, 900), 2),
            )
        )
    cur.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?)", product_rows)

    buyer_ids = list(range(supplier_count + 1, supplier_count + buyer_count + 1))
    customer_rows = []
    for customer_id in range(1, customers + 1):
        company_id = random.choice(buyer_ids)
        dob = date.today() - timedelta(days=random.randint(18 * 365, 78 * 365))
        customer_rows.append(
            (
                customer_id,
                f"DOC{customer_id:09d}",
                f"Customer {customer_id:06d}",
                dob.isoformat(),
                company_id,
            )
        )
    cur.executemany("INSERT INTO end_customers VALUES (?, ?, ?, ?, ?)", customer_rows)

    catalog_rows = []
    for company_id in buyer_ids:
        for product_id, _, _, _, _, default_price in random.sample(product_rows, k=min(80, products)):
            catalog_rows.append((company_id, product_id, round(default_price * random.uniform(0.9, 1.25), 2), 1))
    cur.executemany("INSERT INTO company_catalog VALUES (?, ?, ?, ?)", catalog_rows)

    customers_by_company = {}
    for customer_id, _, _, _, company_id in customer_rows:
        customers_by_company.setdefault(company_id, []).append(customer_id)
    products_by_company = {}
    for company_id, product_id, catalog_price, _ in catalog_rows:
        products_by_company.setdefault(company_id, []).append((product_id, catalog_price))

    order_rows = []
    item_rows = []
    item_id = 1
    start = datetime.utcnow() - timedelta(days=365)
    statuses = ["placed", "paid", "shipped", "delivered", "cancelled"]
    for order_id in range(1, orders + 1):
        company_id = random.choice(buyer_ids)
        customer_id = random.choice(customers_by_company[company_id])
        order_ts = start + timedelta(minutes=random.randint(0, 365 * 24 * 60))
        status = random.choices(statuses, weights=[8, 18, 25, 45, 4])[0]
        order_rows.append((order_id, company_id, customer_id, order_ts.isoformat(timespec="seconds"), status))
        for product_id, price in random.sample(products_by_company[company_id], k=random.randint(1, 5)):
            item_rows.append((item_id, order_id, product_id, random.randint(1, 12), price))
            item_id += 1
    cur.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", order_rows)
    cur.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", item_rows)
    con.commit()
    con.close()


def create_weblogs(seed: int, rows: int, users: int) -> None:
    random.seed(seed + 1)
    reset_file(WEBLOG_FILE)
    start = datetime.utcnow() - timedelta(days=365)
    with WEBLOG_FILE.open("w", encoding="utf-8") as fh:
        for idx in range(rows):
            ip = f"{random.randint(11, 223)}.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"
            username = f"user{random.randint(1, users):06d}"
            ts = start + timedelta(seconds=random.randint(0, 365 * 24 * 60 * 60))
            _, ua = random.choices(USER_AGENTS, weights=[35, 24, 28, 10, 3])[0]
            line = f'{ip} - {username} [{ts.strftime("%d/%b/%Y:%H:%M:%S +0000")}] "GET /catalog HTTP/1.1" 200 512 "-" "{ua}"'
            fh.write(line + "\n")
        fh.write('bad-ip - user999999 [bad-time] "GET /broken HTTP/1.1" 500 0 "-" "-"\n')


def create_leads(seed: int, rows: int) -> None:
    random.seed(seed + 2)
    reset_file(LEADS_FILE)
    with LEADS_FILE.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["lead_id", "company_name", "contact_email", "country_code", "lead_source", "created_at"],
        )
        writer.writeheader()
        for lead_id in range(1, rows + 1):
            country_code, country = random.choice(COUNTRIES)
            writer.writerow(
                {
                    "lead_id": lead_id,
                    "company_name": f"{country} Prospect {lead_id:05d}",
                    "contact_email": f"lead{lead_id:05d}@example.com",
                    "country_code": country_code,
                    "lead_source": random.choice(["linkedin", "webinar", "referral", "paid_search", "event"]),
                    "created_at": (datetime.utcnow() - timedelta(days=random.randint(1, 365))).isoformat(timespec="seconds"),
                }
            )
        writer.writerow(
            {
                "lead_id": "bad",
                "company_name": "",
                "contact_email": "not-an-email",
                "country_code": "??",
                "lead_source": "unknown",
                "created_at": "not-a-date",
            }
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate mock B2B source data, web logs, and marketing leads.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--companies", type=int, default=60)
    parser.add_argument("--customers", type=int, default=2000)
    parser.add_argument("--products", type=int, default=500)
    parser.add_argument("--orders", type=int, default=12000)
    parser.add_argument("--log-rows", type=int, default=50000)
    parser.add_argument("--lead-rows", type=int, default=1000)
    args = parser.parse_args()

    create_source_db(args.seed, args.companies, args.customers, args.products, args.orders)
    create_weblogs(args.seed, args.log_rows, args.customers)
    create_leads(args.seed, args.lead_rows)
    print(f"Generated source DB: {SOURCE_DB}")
    print(f"Generated weblog: {WEBLOG_FILE}")
    print(f"Generated leads: {LEADS_FILE}")


if __name__ == "__main__":
    main()
