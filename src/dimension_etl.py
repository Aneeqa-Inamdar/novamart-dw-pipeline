"""Calendar, customer, product, and store warehouse loaders."""

import logging
from datetime import timedelta

from .base_etl import BaseETL, TransformationError


def clean_name(value):
    return " ".join(value.split()).title()


def make_date_key(value):
    return value.year * 10000 + value.month * 100 + value.day


class DateETL(BaseETL):
    def extract(self):
        return self.fetch("SELECT MIN(order_date), MAX(order_date) FROM novamart_oltp.orders")

    def transform(self, records):
        start, end = records[0]
        if start is None:
            raise TransformationError("The operational database contains no orders.")
        # Cover the full first and last reporting months.
        start = start.replace(day=1)
        end = (end.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        rows = []
        for offset in range((end - start).days + 1):
            day = start + timedelta(days=offset)
            rows.append((
                make_date_key(day), day, day.day, day.month,
                (day.month - 1) // 3 + 1, day.year, day.weekday() >= 5,
            ))
        return rows, 0

    def load(self, records):
        fields = (
            "date_key", "full_date", "day_of_month", "month_number",
            "quarter_number", "calendar_year", "is_weekend",
        )
        self.upsert("dim_date", fields, fields[1:], records)


class CustomerETL(BaseETL):
    def extract(self):
        return self.fetch("""
            SELECT customer_id, full_name, email, city, loyalty_tier, signup_date
            FROM novamart_oltp.customers
            ORDER BY customer_id
        """)

    def transform(self, records):
        rows = []
        identities = {}
        self.source_to_canonical = {}
        missing = merged = cleaned = 0
        for source_id, name, email, city, tier, signed_up in records:
            normalized_name = clean_name(name)
            normalized_email = (email or "").strip().lower() or None
            normalized_city = clean_name(city)
            normalized_tier = clean_name(tier)
            # Missing email is explicitly flagged by NULL and never used to merge.
            if normalized_email is None:
                missing += 1
                canonical_id = source_id
            else:
                identity = (normalized_email, normalized_name.casefold())
                canonical_id = identities.setdefault(identity, source_id)
            self.source_to_canonical[source_id] = canonical_id
            if canonical_id != source_id:
                merged += 1
            else:
                rows.append((
                    source_id, normalized_name, normalized_email, normalized_city,
                    normalized_tier, signed_up,
                ))
            if canonical_id != source_id or normalized_email is None or (
                normalized_name, normalized_email, normalized_city, normalized_tier
            ) != (name, email, city, tier):
                cleaned += 1
        logging.info("Customer quality missing_email=%d duplicates_merged=%d", missing, merged)
        return rows, cleaned

    def load(self, records):
        fields = ("source_customer_id", "full_name", "email", "city", "loyalty_tier", "signup_date")
        self.upsert("dim_customer", fields, fields[1:], records)
        keys = dict(self.fetch("SELECT source_customer_id, customer_key FROM novamart_dw.dim_customer"))
        return {source: keys[canonical] for source, canonical in self.source_to_canonical.items()}


class ProductETL(BaseETL):
    def extract(self):
        return self.fetch("""
            SELECT p.product_id, p.product_name, c.category_id, c.category_name
            FROM novamart_oltp.products AS p
            JOIN novamart_oltp.categories AS c ON c.category_id = p.category_id
        """)

    def transform(self, records):
        rows = [(key, clean_name(name), category_id, category.strip())
                for key, name, category_id, category in records]
        return rows, sum(original != row for original, row in zip(records, rows))

    def load(self, records):
        fields = ("source_product_id", "product_name", "category_id", "category_name")
        self.upsert("dim_product", fields, fields[1:], records)
        return dict(self.fetch("SELECT source_product_id, product_key FROM novamart_dw.dim_product"))


class StoreETL(BaseETL):
    def extract(self):
        return self.fetch("""
            SELECT store_id, store_name, city, region, manager_name, store_type
            FROM novamart_oltp.stores
        """)

    def transform(self, records):
        rows = [(source_id, *(clean_name(value) for value in attributes))
                for source_id, *attributes in records]
        return rows, sum(original != row for original, row in zip(records, rows))

    def load(self, records):
        fields = ("source_store_id", "store_name", "city", "region", "manager_name", "store_type")
        self.upsert("dim_store", fields, fields[1:], records)
        return dict(self.fetch("SELECT source_store_id, store_key FROM novamart_dw.dim_store"))
