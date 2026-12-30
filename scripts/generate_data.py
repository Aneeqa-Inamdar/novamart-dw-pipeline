"""Insert reproducible NovaMart sales with INR amounts into the empty source schema."""

import argparse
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
REGIONAL_CITIES = {
    "North": ("Delhi", "Jaipur"),
    "South": ("Bengaluru", "Chennai"),
    "East": ("Kolkata", "Bhubaneswar"),
    "West": ("Mumbai", "Pune"),
}
PRICE_BANDS = {
    "Electronics": (899, 19999), "Apparel": (399, 4999),
    "Home & Kitchen": (499, 12999), "Groceries": (99, 1199),
    "Sports": (299, 7999), "Beauty": (199, 2999),
}


def month_offset(month, offset):
    year, month_index = divmod(month.year * 12 + month.month - 1 + offset, 12)
    return date(year, month_index + 1, 1)


def generate_rows(end_month=None):
    rng = random.Random(SEED)
    fake = Faker("en_IN")
    fake.seed_instance(SEED)
    end_month = end_month or month_offset(date.today(), -1)
    month_starts = [month_offset(end_month, offset) for offset in range(-23, 2)]
    start_date = month_starts[0]

    categories = list(enumerate(CATEGORIES, start=1))
    stores = []
    for region, cities in REGIONAL_CITIES.items():
        for index, store_type in enumerate(STORE_TYPES):
            online = store_type == "Online"
            stores.append((
                len(stores) + 1, f"{region} {store_type}", None if online else cities[index],
                region, None if online else fake.name(), store_type,
            ))

    products = []
    noisy_products = set(rng.sample(range(1, 73), 7))
    for category_id, category_name in categories:
        low, high = PRICE_BANDS[category_name]
        step = (high - low + 1) // 4
        for item_name in CATEGORIES[category_name]:
            for tier, variant in enumerate(("Basic", "Classic", "Plus", "Premium")):
                product_id = len(products) + 1
                name = f"{item_name} {variant}"
                if product_id in noisy_products:
                    name = f"  {name.lower()}  "
                price = Decimal(rng.randint(low + tier * step, low + (tier + 1) * step - 1))
                products.append((product_id, name, category_id, price))

    customers = []
    cities = [city for regional_cities in REGIONAL_CITIES.values() for city in regional_cities]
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
            customer_id, name, email, rng.choice(cities),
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
    weights = [1.25 if month.month in (10, 11) else 1 for month in month_starts[:24]]
    months = list(range(24)) + rng.choices(range(24), weights=weights, k=976)
    for order_id, month in enumerate(months, start=1):
        month_start = month_starts[month]
        days_in_month = (month_starts[month + 1] - month_start).days
        days = [month_start + timedelta(days=offset) for offset in range(days_in_month)]
        order_date = rng.choices(days, weights=[1.3 if day.weekday() >= 5 else 1 for day in days])[0]
        customer_id = 243 + order_id if order_id <= 7 else rng.randint(1, 250)
        status = "placed" if order_id <= 24 else rng.choices(
            ("placed", "cancelled", "returned"), weights=(97, 2, 1),
        )[0]
        orders.append((order_id, customer_id, rng.randint(1, len(stores)), order_date, status))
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
        ("orders", "order_id, customer_id, store_id, order_date, status", orders),
        ("order_items", "order_item_id, order_id, product_id, quantity, unit_price, "
         "discount_amount", lines),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end-month", type=lambda value: date.fromisoformat(f"{value}-01"),
                        help="Last month of the fixture in YYYY-MM format. Defaults to last full month.")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    user = os.environ.get("DB_USER")
    if not user:
        raise SystemExit("Set DB_USER in the project .env file before running the generator.")

    batches = generate_rows(args.end_month)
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
