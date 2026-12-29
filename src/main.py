"""Run the NovaMart ETL as one transaction and report reconciliation."""

import logging
from pathlib import Path
from time import perf_counter

from .base_etl import TransformationError
from .db_manager import DatabaseConnectionError, DatabaseManager
from .dimension_etl import CustomerETL, DateETL, ProductETL, StoreETL
from .fact_etl import SalesETL


def reconcile(cursor):
    cursor.execute("""
        SELECT COUNT(*), COUNT(DISTINCT order_id),
               COALESCE(SUM(quantity * unit_price - GREATEST(discount_amount, 0)), 0)
        FROM novamart_oltp.order_items
    """)
    expected = cursor.fetchone()
    cursor.execute("""
        SELECT COUNT(*), COUNT(DISTINCT source_order_id), COALESCE(SUM(total_revenue), 0)
        FROM novamart_dw.fact_sales
    """)
    actual = cursor.fetchone()
    if actual != expected:
        raise TransformationError(
            f"Source/warehouse totals differ (lines, orders, revenue): {expected} vs {actual}."
        )
    return actual


def main():
    log_path = Path(__file__).resolve().parents[1] / "novamart_etl.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(log_path, encoding="utf-8")],
    )
    started = perf_counter()
    try:
        with DatabaseManager().transaction() as cursor:
            DateETL(cursor).run()
            customers = CustomerETL(cursor).run()
            products = ProductETL(cursor).run()
            stores = StoreETL(cursor).run()
            SalesETL(cursor, customers, products, stores).run()
            lines, orders, revenue = reconcile(cursor)
    except (DatabaseConnectionError, TransformationError) as error:
        logging.error("ETL failed elapsed=%.3fs: %s", perf_counter() - started, error)
        return 1
    logging.info(
        "ETL committed and reconciled loaded_lines=%d orders=%d revenue_inr=%.2f elapsed=%.3fs",
        lines, orders, revenue, perf_counter() - started,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
