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
        SELECT COUNT(*), COUNT(DISTINCT i.order_id),
               COALESCE(SUM(i.quantity * i.unit_price - GREATEST(i.discount_amount, 0)), 0)
        FROM novamart_oltp.order_items AS i
        JOIN novamart_oltp.orders AS o ON o.order_id = i.order_id
        LEFT JOIN novamart_dw.etl_rejects AS r ON r.source_order_item_id = i.order_item_id
        WHERE o.status = 'placed' AND r.source_order_item_id IS NULL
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


def run_pipeline(cursor):
    cursor.execute("USE novamart_dw")
    dimensions = [DateETL(cursor), CustomerETL(cursor), ProductETL(cursor), StoreETL(cursor)]
    _, customers, products, stores = [stage.run() for stage in dimensions]
    sales = SalesETL(cursor, customers, products, stores)
    sales.run()
    cursor.execute("""
        DELETE f FROM novamart_dw.fact_sales AS f
        LEFT JOIN novamart_oltp.order_items AS i ON i.order_item_id = f.source_order_item_id
        LEFT JOIN novamart_oltp.orders AS o ON o.order_id = i.order_id
        LEFT JOIN novamart_dw.etl_rejects AS r ON r.source_order_item_id = f.source_order_item_id
        WHERE i.order_item_id IS NULL OR o.status <> 'placed' OR r.source_order_item_id IS NOT NULL
    """)
    removed = cursor.rowcount
    lines, orders, revenue = reconcile(cursor)
    cursor.execute("""
        INSERT INTO novamart_dw.etl_run_metadata (pipeline_name, last_success_at_utc)
        VALUES ('sales', UTC_TIMESTAMP(6)) AS incoming
        ON DUPLICATE KEY UPDATE last_success_at_utc = incoming.last_success_at_utc
    """)
    return (
        sum(stage.extracted for stage in [*dimensions, sales]),
        sum(stage.cleaned for stage in [*dimensions, sales]),
        len(sales.rejects), removed, lines, orders, revenue,
    )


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
            extracted, cleaned, rejected, removed, lines, orders, revenue = run_pipeline(cursor)
    except (DatabaseConnectionError, TransformationError) as error:
        logging.error("ETL failed errors=1 committed_lines=0 elapsed=%.3fs: %s",
                      perf_counter() - started, error)
        return 1
    except Exception:
        logging.exception("ETL failed errors=1 committed_lines=0 elapsed=%.3fs",
                          perf_counter() - started)
        return 1
    logging.info(
        "ETL committed and reconciled extracted=%d cleaned=%d rejected=%d removed=%d "
        "loaded_lines=%d errors=0 orders=%d revenue_usd=%.2f elapsed=%.3fs",
        extracted, cleaned, rejected, removed, lines, orders, revenue, perf_counter() - started,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
