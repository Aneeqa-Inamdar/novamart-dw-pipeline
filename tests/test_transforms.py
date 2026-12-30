from datetime import date
from decimal import Decimal

from src.dimension_etl import CustomerETL, clean_name
from src.fact_etl import SalesETL


def test_name_cleaning():
    assert clean_name("  PRIYA   sharma ") == "Priya Sharma"


def test_customer_deduplication_preserves_unrelated_missing_emails():
    stage = CustomerETL(None)
    signed_up = date(2024, 1, 1)
    rows, cleaned = stage.transform([
        (1, "  PRIYA SHARMA", " PRIYA@example.test ", "delhi", "gold", signed_up),
        (2, "Priya Sharma", "priya@example.test", "Delhi", "Gold", signed_up),
        (3, "Priya Sharma", None, "Delhi", "Gold", signed_up),
        (4, "Priya Sharma", None, "Delhi", "Gold", signed_up),
    ])
    assert stage.source_to_canonical == {1: 1, 2: 1, 3: 3, 4: 4}
    assert [row[0] for row in rows] == [1, 3, 4]
    assert cleaned == 4


def test_discount_cleaning_revenue_and_rejection():
    stage = SalesETL(None, {1: 101}, {2: 202}, {3: 303})
    day = date(2026, 1, 1)
    rows, corrected = stage.transform([
        (1, 10, day, 1, 2, 3, 2, Decimal("12.34"), Decimal("-1.00")),
        (2, 10, day, 1, 2, 3, 2, Decimal("12.34"), Decimal("3.21")),
        (3, 10, day, 1, 2, 3, 0, Decimal("12.34"), Decimal("0.00")),
        (4, 10, day, 99, 2, 3, 2, Decimal("12.34"), Decimal("0.00")),
    ])
    assert corrected == 1
    assert rows[0][-2:] == (Decimal("0.00"), Decimal("24.68"))
    assert rows[1][-2:] == (Decimal("3.21"), Decimal("21.47"))
    assert [line for line, _ in stage.rejects] == [3, 4]
