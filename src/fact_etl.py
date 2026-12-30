"""Sales extraction, monetary cleaning, and warehouse key resolution."""

import logging
from decimal import Decimal

import pandas as pd

from .base_etl import BaseETL
from .dimension_etl import make_date_key


class SalesETL(BaseETL):
    def __init__(self, cursor, customers, products, stores):
        super().__init__(cursor)
        self.customers = customers
        self.products = products
        self.stores = stores
        self.rejects = []

    def extract(self):
        return self.fetch("""
            SELECT i.order_item_id, o.order_id, o.order_date, o.customer_id,
                   i.product_id, o.store_id, i.quantity, i.unit_price, i.discount_amount
            FROM novamart_oltp.order_items AS i
            JOIN novamart_oltp.orders AS o ON o.order_id = i.order_id
            WHERE o.status = 'placed'
            ORDER BY i.order_item_id
        """)

    def transform(self, records):
        rows = []
        self.rejects = []
        discounts = pd.Series((row[-1] for row in records), dtype=object)
        cleaned = discounts.map(lambda value: max(value, Decimal("0.00")))
        corrected = int(discounts.ne(cleaned).sum())
        for record, cleaned_discount in zip(records, cleaned, strict=True):
            line, order, day, customer, product, store, quantity, price, _ = record
            revenue = quantity * price - cleaned_discount
            if quantity <= 0 or price <= 0 or revenue < 0:
                self.rejects.append((line, "Invalid quantity, unit price, or line discount"))
                continue
            try:
                rows.append((
                    line, order, make_date_key(day), self.customers[customer],
                    self.products[product], self.stores[store], quantity, price,
                    cleaned_discount, revenue,
                ))
            except KeyError:
                self.rejects.append((line, "Missing customer, product, or store dimension key"))
        logging.info("Sales quality negative_discounts_corrected=%d", corrected)
        return rows, corrected

    def load(self, records):
        fields = (
            "source_order_item_id", "source_order_id", "date_key", "customer_key",
            "product_key", "store_key", "quantity_sold", "unit_price",
            "discount_amount", "total_revenue",
        )
        self.upsert("fact_sales", fields, fields[1:], records)
        self.cursor.execute("DELETE FROM novamart_dw.etl_rejects")
        self.upsert(
            "etl_rejects", ("source_order_item_id", "reason"), ("reason",), self.rejects,
        )
