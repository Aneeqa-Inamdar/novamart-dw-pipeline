"""Insert reproducible NovaMart sales with INR amounts into the empty source schema."""

import os
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv
from faker import Faker


SEED = 42
CATEGORIES = {
    "Electronics": ("Headphones", "Keyboard", "Speakers"),
    "Apparel": ("T-Shirt", "Hoodie", "Jacket"),
    "Home & Kitchen": ("Cookware Set", "Desk Lamp", "Blender"),
    "Groceries": ("Coffee", "Pasta", "Olive Oil"),
    "Sports": ("Yoga Mat", "Dumbbells", "Tennis Racket"),
    "Beauty": ("Cleanser", "Moisturizer", "Shampoo"),
}
REGIONS = ("North", "South", "East", "West")
STORE_TYPES = ("Flagship", "Express", "Online")


def generate_rows():
    rng = random.Random(SEED)
    fake = Faker("en_US")
    fake.seed_instance(SEED)
    start_date = date(2024, 1, 1)
    month_starts = [
        date(2024 + month // 12, month % 12 + 1, 1) for month in range(19)
    ]

    categories = list(enumerate(CATEGORIES, start=1))
    stores = []
    for region in REGIONS:
        for store_type in STORE_TYPES:
            stores.append((
                len(stores) + 1, f"{region} {store_type}", fake.city(),
                region, fake.name(), store_type,
            ))

    products = []
    noisy_products = set(rng.sample(range(1, 73), 7))
    for category_id, category_name in categories:
        for item_name in CATEGORIES[category_name]:
            for variant in ("Basic", "Classic", "Plus", "Premium"):
                product_id = len(products) + 1
                name = f"{item_name} {variant}"
                if product_id in noisy_products:
                    name = f"  {name.lower()}  "
                price = Decimal(rng.randint(500, 120000)).scaleb(-2)
                products.append((product_id, name, category_id, price))

    customers = []
    missing_emails = set(rng.sample(range(1, 244), 20))
    noisy_customers = set(rng.sample(range(1, 244), 24))
    for customer_id in range(1, 244):
        name = fake.name()
        if customer_id in noisy_customers:
            name = f"  {name.lower()}  "
        email = None if customer_id in missing_emails else (
            f"customer{customer_id:03d}@example.test"
        )
        customers.append((
            customer_id, name, email, fake.city(),
            rng.choice(("Standard", "Silver", "Gold")),
            start_date - timedelta(days=rng.randint(1, 730)),
        ))
    duplicate_sources = rng.sample([row for row in customers if row[2]], 7)
    for source in duplicate_sources:
        customers.append((len(customers) + 1, *source[1:]))

    orders = []
    lines = []
    line_counts = [1, 2, 2, 3, 4] * 200
    rng.shuffle(line_counts)
    for order_id in range(1, 1001):
        month = (order_id - 1) % 18
        month_start = month_starts[month]
        days_in_month = (month_starts[month + 1] - month_start).days
        order_date = month_start + timedelta(days=rng.randrange(days_in_month))
        customer_id = 243 + order_id if order_id <= 7 else rng.randint(1, 250)
        orders.append((order_id, customer_id, rng.randint(1, len(stores)), order_date))
        for product in rng.sample(products, line_counts[order_id - 1]):
            product_id, _, _, price = product
            quantity = rng.randint(1, 10)
            discount = (quantity * price * rng.choice((
                Decimal("0.00"), Decimal("0.05"), Decimal("0.10"),
            ))).quantize(Decimal("0.01"))
            lines.append((len(lines) + 1, order_id, product_id, quantity, price, discount))

    for index in rng.sample(range(len(lines)), round(len(lines) * 0.02)):
        lines[index] = (*lines[index][:-1], Decimal("-1.00"))

    return (
        ("categories", "category_id, category_name", categories),
        ("stores", "store_id, store_name, city, region, manager_name, store_type", stores),
        ("products", "product_id, product_name, category_id, unit_price", products),
        ("customers", "customer_id, full_name, email, city, loyalty_tier, signup_date",
         customers),
        ("orders", "order_id, customer_id, store_id, order_date", orders),
        ("order_items", "order_item_id, order_id, product_id, quantity, unit_price, "
         "discount_amount", lines),
    )


def main():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    user = os.environ.get("DB_USER")
    if not user:
        raise SystemExit("Set DB_USER in the project .env file before running the generator.")

    batches = generate_rows()
    try:
        with mysql.connector.connect(
            host=os.environ.get("DB_HOST", "127.0.0.1"),
            port=int(os.environ.get("DB_PORT", "3306")),
            user=user,
            password=os.environ.get("DB_PASSWORD", ""),
            database="novamart_oltp",
            autocommit=False,
        ) as connection:
            with connection.cursor() as cursor:
                # Table and column names below come only from the fixed batch definitions.
                for table, _, _ in batches:
                    cursor.execute(f"SELECT EXISTS(SELECT 1 FROM novamart_oltp.{table})")
                    if cursor.fetchone()[0]:
                        raise SystemExit(
                            f"Stopped: novamart_oltp.{table} already contains data. "
                            "The generator only seeds an empty schema."
                        )
                for table, columns, rows in batches:
                    placeholders = ", ".join(["%s"] * len(rows[0]))
                    cursor.executemany(
                        f"INSERT INTO novamart_oltp.{table} ({columns}) VALUES ({placeholders})",
                        rows,
                    )
            connection.commit()
    except mysql.connector.Error as error:
        raise SystemExit(f"Could not seed novamart_oltp: {error.msg}") from None
    except ValueError:
        raise SystemExit("DB_PORT must be a valid MySQL port number.") from None

    for table, _, rows in batches:
        print(f"{table:12} {len(rows):>5,} rows inserted")


if __name__ == "__main__":
    main()
