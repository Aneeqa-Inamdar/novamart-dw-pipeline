"""Exercise the full workflow against a dedicated, empty MySQL instance."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.db_manager import DatabaseManager
from src.main import run_pipeline


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(os.getenv("NOVAMART_TEST_MYSQL") != "1", reason="Requires empty test MySQL")
def test_load_rerun_and_source_changes():
    manager = DatabaseManager()
    # MySQL DDL commits implicitly. Refuse to run against either existing schema.
    with manager.transaction() as cursor:
        cursor.execute("""
            SELECT schema_name FROM information_schema.schemata
            WHERE schema_name IN ('novamart_oltp', 'novamart_dw')
        """)
        assert not cursor.fetchall(), "Use a dedicated, empty MySQL test instance."
    with manager.transaction() as cursor:
        for name in ("01_oltp_schema.sql", "02_dw_schema.sql"):
            cursor.execute((ROOT / "sql" / name).read_text(encoding="utf-8"))
            while cursor.nextset():
                pass
    subprocess.run(
        [sys.executable, "scripts/generate_data.py", "--end-month", "2026-11"],
        cwd=ROOT, check=True,
    )
    subprocess.run([sys.executable, "-m", "src.main"], cwd=ROOT, check=True)
    with manager.transaction() as cursor:
        initial = run_pipeline(cursor)
        cursor.execute("""
            SELECT last_success_at_utc FROM novamart_dw.etl_run_metadata
            WHERE pipeline_name = 'sales'
        """)
        assert cursor.fetchone()[0] is not None
    with manager.transaction() as cursor:
        assert run_pipeline(cursor) == initial
        cursor.execute("""
            SELECT customer_key, source_customer_id FROM novamart_dw.dim_customer
            ORDER BY customer_key LIMIT 1
        """)
        customer_key, customer_id = cursor.fetchone()
        cursor.execute("""
            UPDATE novamart_oltp.customers SET loyalty_tier = 'Test Tier' WHERE customer_id = %s
        """, (customer_id,))
        cursor.execute("""
            SELECT source_order_item_id, source_order_id, total_revenue
            FROM novamart_dw.fact_sales ORDER BY source_order_item_id LIMIT 1
        """)
        line_to_delete, order_to_keep, deleted_revenue = cursor.fetchone()
        cursor.execute("""
            SELECT source_order_id, COUNT(*), SUM(total_revenue) FROM novamart_dw.fact_sales
            WHERE source_order_id <> %s GROUP BY source_order_id ORDER BY source_order_id LIMIT 1
        """, (order_to_keep,))
        order_to_cancel, cancelled_lines, cancelled_revenue = cursor.fetchone()
        cursor.execute("DELETE FROM novamart_oltp.order_items WHERE order_item_id = %s",
                       (line_to_delete,))
        cursor.execute("UPDATE novamart_oltp.orders SET status = 'cancelled' WHERE order_id = %s",
                       (order_to_cancel,))
    with manager.transaction() as cursor:
        updated = run_pipeline(cursor)
        assert updated[3] == 1 + cancelled_lines
        assert updated[4] == initial[4] - 1 - cancelled_lines
        assert updated[6] == initial[6] - deleted_revenue - cancelled_revenue
        cursor.execute("""
            SELECT customer_key, loyalty_tier FROM novamart_dw.dim_customer
            WHERE source_customer_id = %s
        """, (customer_id,))
        assert cursor.fetchone() == (customer_key, "Test Tier")
    with manager.transaction(readonly=True) as cursor:
        cursor.execute((ROOT / "sql" / "03_analytics_queries.sql").read_text(encoding="utf-8"))
        reports = []
        while True:
            if cursor.with_rows:
                reports.append(cursor.fetchall())
            if not cursor.nextset():
                break
        assert len(reports) == 4
        assert len(reports[0]) == 24
        assert sum(row[1] for row in reports[0]) == updated[6]

    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=30).run()
    assert not app.exception and not app.error
    assert any("Warehouse last loaded" in caption.value for caption in app.caption)
    app.multiselect[0].select("West").run()
    app.radio[0].set_value("Same period last year").run()
    assert not app.exception and not app.error
