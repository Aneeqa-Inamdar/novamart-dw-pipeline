-- NovaMart business reports. Run after the Python ETL has loaded the warehouse.
-- Monetary columns are in Indian rupees (INR). All four reports are read-only.
USE novamart_dw;

-- 1. Monthly revenue growth across all stores.
-- The calendar includes months with no sales. Growth is undefined when the
-- previous month is missing or its revenue is zero.
WITH monthly_revenue AS (
    SELECT
        d.calendar_year,
        d.month_number,
        COALESCE(SUM(f.total_revenue), 0.00) AS revenue_inr
    FROM dim_date AS d
    LEFT JOIN fact_sales AS f ON f.date_key = d.date_key
    GROUP BY d.calendar_year, d.month_number
),
monthly_comparison AS (
    SELECT
        calendar_year,
        month_number,
        revenue_inr,
        LAG(revenue_inr) OVER (ORDER BY calendar_year, month_number) AS prior_revenue_inr
    FROM monthly_revenue
)
SELECT
    CONCAT(calendar_year, '-', LPAD(month_number, 2, '0')) AS sales_month,
    revenue_inr,
    prior_revenue_inr,
    ROUND(100 * (revenue_inr - prior_revenue_inr) / NULLIF(prior_revenue_inr, 0), 2)
        AS month_over_month_growth_pct
FROM monthly_comparison
ORDER BY calendar_year, month_number;

-- 2. Top three product ranks by units sold within each region and category.
-- Tied products share a rank, so a group can return more than three products.
WITH product_sales AS (
    SELECT
        s.region,
        p.category_id,
        p.category_name,
        p.source_product_id,
        p.product_name,
        SUM(f.quantity_sold) AS units_sold,
        SUM(f.total_revenue) AS revenue_inr
    FROM fact_sales AS f
    JOIN dim_store AS s ON s.store_key = f.store_key
    JOIN dim_product AS p ON p.product_key = f.product_key
    GROUP BY s.region, p.category_id, p.category_name, p.source_product_id, p.product_name
),
ranked_products AS (
    SELECT
        product_sales.*,
        DENSE_RANK() OVER (PARTITION BY region, category_id ORDER BY units_sold DESC)
            AS product_rank
    FROM product_sales
)
SELECT region, category_name, source_product_id, product_name, product_rank,
       units_sold, revenue_inr
FROM ranked_products
WHERE product_rank <= 3
ORDER BY region, category_name, product_rank, source_product_id;

-- 3. Lifetime spend tiers for customers with at least one order in reporting data.
-- Demo thresholds: Gold >= INR 40,000, Silver >= INR 20,000, Bronze below INR 20,000.
-- Spending tier is calculated from sales independently of the source loyalty tier.
WITH customer_spend AS (
    SELECT
        c.source_customer_id,
        COUNT(DISTINCT f.source_order_id) AS orders_placed,
        SUM(CASE WHEN f.sales_key IS NOT NULL THEN f.total_revenue ELSE 0.00 END)
            AS lifetime_spend_inr
    FROM dim_customer AS c
    LEFT JOIN fact_sales AS f ON f.customer_key = c.customer_key
    GROUP BY c.customer_key, c.source_customer_id
    HAVING COUNT(f.sales_key) > 0
)
SELECT
    source_customer_id,
    orders_placed,
    lifetime_spend_inr,
    CASE
        WHEN lifetime_spend_inr >= 40000 THEN 'Gold'
        WHEN lifetime_spend_inr >= 20000 THEN 'Silver'
        ELSE 'Bronze'
    END AS spending_tier
FROM customer_spend
ORDER BY lifetime_spend_inr DESC, source_customer_id;

-- 4. Weekend versus weekday demand. An order with multiple lines counts once.
SELECT
    CASE WHEN d.is_weekend = 1 THEN 'Weekend' ELSE 'Weekday' END AS day_type,
    COUNT(DISTINCT f.source_order_id) AS orders_placed,
    SUM(f.quantity_sold) AS units_sold,
    SUM(f.total_revenue) AS revenue_inr,
    ROUND(SUM(f.total_revenue) / NULLIF(COUNT(DISTINCT f.source_order_id), 0), 2)
        AS average_order_value_inr
FROM fact_sales AS f
JOIN dim_date AS d ON d.date_key = f.date_key
GROUP BY d.is_weekend
ORDER BY d.is_weekend;
