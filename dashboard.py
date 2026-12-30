"""NovaMart client dashboard (read-only). Run: python -m streamlit run dashboard.py"""

import altair as alt
import pandas as pd
import streamlit as st

from src.db_manager import DatabaseConnectionError, DatabaseManager

TEAL, MARIGOLD = "#0F766E", "#E8A317"

SALES_SQL = """
SELECT d.full_date, d.is_weekend, f.source_order_id AS order_id, f.customer_key,
       c.source_customer_id AS customer, s.store_name, s.region, s.store_type,
       p.product_name, p.category_name, f.quantity_sold AS units,
       f.discount_amount AS discount, f.total_revenue AS revenue
FROM novamart_dw.fact_sales f
JOIN novamart_dw.dim_date d USING (date_key)
JOIN novamart_dw.dim_customer c USING (customer_key)
JOIN novamart_dw.dim_store s USING (store_key)
JOIN novamart_dw.dim_product p USING (product_key)
"""


@st.cache_data(ttl=60, show_spinner="Loading sales…")
def load_sales():
    with DatabaseManager(reporting=True).transaction(readonly=True) as cursor:
        cursor.execute(SALES_SQL)
        frame = pd.DataFrame(cursor.fetchall(), columns=cursor.column_names)
        cursor.execute("""
            SELECT last_success_at_utc FROM novamart_dw.etl_run_metadata
            WHERE pipeline_name = 'sales'
        """)
        last_load = cursor.fetchone()
    frame["full_date"] = pd.to_datetime(frame["full_date"])
    frame["month"] = frame["full_date"].dt.to_period("M")
    for column in ("units", "discount", "revenue"):
        frame[column] = frame[column].astype(float)
    return frame, last_load[0] if last_load else None


def rupees(amount):
    whole, fraction = f"{abs(amount):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    while head:
        tail = f"{head[-2:]},{tail}"
        head = head[:-2]
    return f"{'-' if amount < 0 else ''}₹{tail}.{fraction}"


def totals(frame):
    revenue, orders = frame["revenue"].sum(), frame["order_id"].nunique()
    return revenue, orders, frame["units"].sum(), revenue / orders if orders else 0


def change(now, before, comparison):
    return f"{(now - before) / before:+.1%} {comparison}" if before else None


def ranked_bars(frame, field, title, limit=10):
    data = frame.groupby(field, as_index=False)["revenue"].sum().nlargest(limit, "revenue")
    st.subheader(title)
    chart = alt.Chart(data).mark_bar(color=TEAL, cornerRadiusEnd=3).encode(
        x=alt.X("revenue:Q", title="Revenue (₹)"),
        y=alt.Y(f"{field}:N", sort="-x", title=None),
        tooltip=[alt.Tooltip(f"{field}:N", title="Name"),
                 alt.Tooltip("revenue:Q", title="Revenue (₹)", format=",.0f")],
    )
    st.altair_chart(chart, width="stretch")


def main():
    st.set_page_config(page_title="NovaMart sales", layout="wide")
    try:
        sales, last_load = load_sales()
    except DatabaseConnectionError:
        st.error("Sales could not load. Check that MySQL is running and .env is correct.")
        return
    if sales.empty:
        st.info("No sales yet. Run python -m src.main, then refresh.")
        return

    months = list(pd.period_range(sales["month"].min(), sales["month"].max(), freq="M"))
    with st.sidebar:
        st.header("Filters")
        start, end = st.select_slider(
            "Months", options=months, value=(months[max(0, len(months) - 6)], months[-1]),
            format_func=lambda m: m.strftime("%b %Y"),
        )
        picks = {column: st.multiselect(label, sorted(sales[column].unique()), placeholder="All")
                 for column, label in (("region", "Region"), ("store_type", "Store type"),
                                       ("category_name", "Category"))}
        comparison = st.radio("Compare with", ("Previous period", "Same period last year"))
        if st.button("Refresh data", width="stretch"):
            load_sales.clear()
            st.rerun()

    scope = sales
    for column, chosen in picks.items():
        if chosen:
            scope = scope[scope[column].isin(chosen)]
    now = scope[scope["month"].between(start, end)]

    st.title("NovaMart sales")
    st.caption(f"{start.strftime('%b %Y')} to {end.strftime('%b %Y')}. "
               f"Data ends {sales['full_date'].max():%d %b %Y}. Synthetic demo data.")
    if last_load:
        st.caption(f"Warehouse last loaded {last_load:%d %b %Y, %H:%M} UTC.")
    if now.empty:
        st.info("No sales match these filters. Remove a filter or widen the months.")
        return

    length = (end - start).n + 1
    offset = 12 if comparison == "Same period last year" else length
    previous = scope[scope["month"].between(start - offset, end - offset)]
    has_previous = start - offset >= months[0]
    current = totals(now)
    before = totals(previous) if has_previous else (0, 0, 0, 0)

    top_region = now.groupby("region")["revenue"].sum()
    top_category = now.groupby("category_name")["revenue"].sum()
    if current[0] > 0:
        st.markdown(
            f"#### {top_region.idxmax()} brings in the most revenue "
            f"({top_region.max() / current[0]:.0%}), and {top_category.idxmax()} "
            f"is the leading category."
        )
    labels = ("Net revenue", "Orders", "Units sold", "Average order value")
    values = (rupees(current[0]), f"{current[1]:,}", f"{current[2]:,.0f}", rupees(current[3]))
    for box, label, value, a, b in zip(st.columns(4), labels, values, current, before):
        box.metric(label, value, change(a, b, f"vs {comparison.lower()}"), border=True)

    overview, products, customers = st.tabs(["Overview", "Products and stores", "Customers"])
    with overview:
        st.subheader("Revenue by month")
        trend = (
            now.groupby("month")["revenue"].sum()
            .reindex(pd.period_range(start, end, freq="M"), fill_value=0)
            .rename_axis("month").reset_index()
        )
        trend["month"] = trend["month"].dt.to_timestamp()
        st.altair_chart(
            alt.Chart(trend).mark_line(color=TEAL, strokeWidth=3, point=True).encode(
                x=alt.X("yearmonth(month):T", title=None),
                y=alt.Y("revenue:Q", title="Revenue (₹)"),
                tooltip=[alt.Tooltip("yearmonth(month):T", title="Month"),
                         alt.Tooltip("revenue:Q", title="Revenue (₹)", format=",.0f")],
            ), width="stretch")
        left, right = st.columns(2)
        with left:
            ranked_bars(now, "region", "Revenue by region")
        with right:
            st.subheader("Average daily orders")
            days = pd.date_range(start.start_time, end.end_time.normalize())
            day_counts = {"Weekday": int((days.day_of_week < 5).sum()),
                          "Weekend": int((days.day_of_week >= 5).sum())}
            orders = now.groupby("is_weekend")["order_id"].nunique()
            daily = pd.DataFrame(
                [{"day": name, "orders": orders.get(flag, 0) / day_counts[name]}
                 for flag, name in enumerate(day_counts)])
            st.altair_chart(
                alt.Chart(daily).mark_bar(cornerRadiusEnd=3).encode(
                    x=alt.X("day:N", title=None, axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("orders:Q", title="Orders per day"),
                    color=alt.Color("day:N", legend=None,
                                    scale=alt.Scale(range=[TEAL, MARIGOLD])),
                    tooltip=[alt.Tooltip("orders:Q", format=".2f")],
                ), width="stretch")
    with products:
        left, right = st.columns(2)
        with left:
            ranked_bars(now, "product_name", "Top 10 products by revenue")
        with right:
            ranked_bars(now, "store_name", "Top 10 stores by revenue")
        ranked_bars(now, "category_name", "Revenue by category")
    with customers:
        st.caption("Tiers use lifetime spend across all sales, so filters do not change a "
                   "customer's tier. The table lists customers who bought in this selection.")
        lifetime = sales.groupby("customer_key")["revenue"].sum()
        table = now.groupby(["customer_key", "customer"]).agg(
            orders=("order_id", "nunique"), spend=("revenue", "sum")).reset_index()
        table["tier"] = table["customer_key"].map(lifetime).map(
            lambda v: "Gold" if v >= 40000 else "Silver" if v >= 20000 else "Bronze")
        counts = table["tier"].value_counts()
        for box, tier in zip(st.columns(3), ("Gold", "Silver", "Bronze")):
            box.metric(f"{tier} customers", int(counts.get(tier, 0)), border=True)
        st.dataframe(
            table.sort_values("spend", ascending=False)[["customer", "tier", "orders", "spend"]],
            hide_index=True, width="stretch",
            column_config={"customer": "Customer ID", "tier": "Tier", "orders": "Orders",
                           "spend": st.column_config.NumberColumn("Spend (₹)", format="%.2f")},
        )


if __name__ == "__main__":
    main()
