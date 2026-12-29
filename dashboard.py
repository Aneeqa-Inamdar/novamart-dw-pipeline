"""Read-only NovaMart reporting dashboard."""

from collections import Counter
from pathlib import Path

import streamlit as st

from src.db_manager import DatabaseConnectionError, DatabaseManager


REPORTS_PATH = Path(__file__).resolve().parent / "sql" / "03_analytics_queries.sql"
TIERS = ("Gold", "Silver", "Bronze")


@st.cache_data(ttl=60, show_spinner="Loading reports…")
def load_reports():
    """Use the same SQL reports available for review in MySQL Workbench."""
    reports = []
    with DatabaseManager().transaction(readonly=True) as cursor:
        cursor.execute(REPORTS_PATH.read_text(encoding="utf-8"))
        while True:
            if cursor.with_rows:
                reports.append([dict(zip(cursor.column_names, row)) for row in cursor.fetchall()])
            if not cursor.nextset():
                break
    if len(reports) != 4:
        raise RuntimeError("The reporting script must return four result sets.")
    return reports


def rupees(amount):
    whole, fraction = f"{amount:.2f}".split(".")
    leading, tail = whole[:-3], whole[-3:]
    while leading:
        tail = f"{leading[-2:]},{tail}"
        leading = leading[:-2]
    return f"₹{tail}.{fraction}"


def show_revenue(monthly):
    st.subheader("Monthly revenue")
    st.line_chart(
        [{"Month": row["sales_month"], "Revenue (INR)": float(row["revenue_inr"])}
         for row in monthly],
        x="Month", y="Revenue (INR)", color="#137864",
    )
    with st.expander("Monthly results"):
        st.dataframe(
            [{"Month": row["sales_month"], "Revenue": rupees(row["revenue_inr"]),
              "Prior month": rupees(row["prior_revenue_inr"])
              if row["prior_revenue_inr"] is not None else "—",
              "Month-over-month growth (%)": row["month_over_month_growth_pct"]}
             for row in monthly],
            hide_index=True,
        )


def show_products(products):
    regions = sorted({row["region"] for row in products})
    if not regions:
        st.info("Product rankings will appear after sales are loaded.")
        return
    st.subheader("Top products")
    region = st.selectbox("Region", regions)
    regional_rows = [row for row in products if row["region"] == region]
    category = st.selectbox("Category", sorted({row["category_name"] for row in regional_rows}))
    st.caption("Ranked by units sold. Products with the same sales volume share a rank.")
    st.dataframe(
        [{"Rank": row["product_rank"], "Product": row["product_name"],
          "Units sold": int(row["units_sold"]), "Revenue": rupees(row["revenue_inr"])}
         for row in regional_rows if row["category_name"] == category],
        hide_index=True,
    )


def show_customers(customers):
    counts = Counter(row["spending_tier"] for row in customers)
    st.subheader("Customer spending")
    st.caption("Tiers use lifetime spending in the available sales history.")
    st.bar_chart(
        [{"Tier": tier, "Customers": counts[tier]} for tier in TIERS],
        x="Tier", y="Customers", color="#137864", sort=False,
    )
    st.dataframe(
        [{"Tier": tier, "Customers": counts[tier], "Lifetime spend": threshold}
         for tier, threshold in zip(TIERS, ("₹40,000 and above", "₹20,000 to below ₹40,000",
                                           "Below ₹20,000"))],
        hide_index=True,
    )


def show_day_types(day_types):
    st.subheader("Weekday and weekend performance")
    st.bar_chart(
        [{"Day type": row["day_type"], "Orders": row["orders_placed"]} for row in day_types],
        x="Day type", y="Orders", color="#137864",
    )
    st.dataframe(
        [{"Day type": row["day_type"], "Orders": row["orders_placed"],
          "Units sold": int(row["units_sold"]), "Revenue": rupees(row["revenue_inr"]),
          "Average order value": rupees(row["average_order_value_inr"])}
         for row in day_types],
        hide_index=True,
    )


def main():
    st.set_page_config(page_title="NovaMart | Sales Dashboard", layout="wide")
    title, actions = st.columns([4, 1], vertical_alignment="bottom")
    with title:
        st.title("NovaMart Sales Dashboard")
    with actions:
        if st.button("Refresh data", icon=":material/refresh:"):
            load_reports.clear()
    try:
        monthly, products, customers, day_types = load_reports()
    except (DatabaseConnectionError, OSError, RuntimeError):
        st.error("Reports could not load. Check that MySQL is running, the connection settings "
                 "are correct, and the warehouse schema has been created.")
        return
    if not day_types:
        st.info("The warehouse has no sales yet. Run the Python ETL, then refresh this page.")
        return

    st.caption(f"Synthetic sales data · {monthly[0]['sales_month']} to "
               f"{monthly[-1]['sales_month']} · Indian rupees")
    latest_month = monthly[-1]
    growth = latest_month["month_over_month_growth_pct"]
    growth_delta = f"{growth:+.2f}% vs prior month" if growth is not None else None
    revenue = sum(row["revenue_inr"] for row in day_types)
    orders = sum(row["orders_placed"] for row in day_types)
    units = sum(row["units_sold"] for row in day_types)
    metrics = st.columns(4)
    metrics[0].metric("Total revenue", rupees(revenue))
    metrics[1].metric("Orders", f"{orders:,}")
    metrics[2].metric("Units sold", f"{int(units):,}")
    metrics[3].metric("Latest month revenue", rupees(latest_month["revenue_inr"]), growth_delta)

    revenue_tab, products_tab, customers_tab, demand_tab = st.tabs(
        ["Revenue", "Top products", "Customer tiers", "Weekday vs. weekend"]
    )
    with revenue_tab:
        show_revenue(monthly)
    with products_tab:
        show_products(products)
    with customers_tab:
        show_customers(customers)
    with demand_tab:
        show_day_types(day_types)


if __name__ == "__main__":
    main()
