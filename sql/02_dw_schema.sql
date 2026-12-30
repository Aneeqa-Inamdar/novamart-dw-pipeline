-- Phase 2 | NovaMart analytical warehouse
-- Run once when novamart_dw does not exist. The ETL populates the calendar
-- and the other dimensions before loading sales.
CREATE DATABASE novamart_dw
    CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE novamart_dw;

CREATE TABLE dim_date (
    date_key INT NOT NULL,
    full_date DATE NOT NULL,
    day_of_month TINYINT UNSIGNED NOT NULL,
    month_number TINYINT UNSIGNED NOT NULL,
    quarter_number TINYINT UNSIGNED NOT NULL,
    calendar_year SMALLINT UNSIGNED NOT NULL,
    is_weekend BOOLEAN NOT NULL,
    PRIMARY KEY (date_key),
    UNIQUE KEY uq_dim_date_full_date (full_date)
) ENGINE = InnoDB;

-- Current sales-line rejects. Keep IDs and reasons without customer data.
CREATE TABLE etl_rejects (
    source_order_item_id INT NOT NULL,
    reason VARCHAR(255) NOT NULL,
    rejected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source_order_item_id)
) ENGINE = InnoDB;

CREATE TABLE etl_run_metadata (
    pipeline_name VARCHAR(40) NOT NULL,
    last_success_at_utc DATETIME(6) NOT NULL,
    PRIMARY KEY (pipeline_name)
) ENGINE = InnoDB;

-- Type 1 keeps a stable key and updates the current customer attributes.
CREATE TABLE dim_customer (
    customer_key BIGINT NOT NULL AUTO_INCREMENT,
    source_customer_id INT NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(254) NULL,
    city VARCHAR(100) NOT NULL,
    loyalty_tier VARCHAR(20) NOT NULL,
    signup_date DATE NOT NULL,
    PRIMARY KEY (customer_key),
    UNIQUE KEY uq_dim_customer_source (source_customer_id)
) ENGINE = InnoDB;

CREATE TABLE dim_product (
    product_key BIGINT NOT NULL AUTO_INCREMENT,
    source_product_id INT NOT NULL,
    product_name VARCHAR(150) NOT NULL,
    category_id INT NOT NULL,
    category_name VARCHAR(100) NOT NULL,
    PRIMARY KEY (product_key),
    UNIQUE KEY uq_dim_product_source (source_product_id)
) ENGINE = InnoDB;

CREATE TABLE dim_store (
    store_key BIGINT NOT NULL AUTO_INCREMENT,
    source_store_id INT NOT NULL,
    store_name VARCHAR(120) NOT NULL,
    city VARCHAR(100) NULL,
    region VARCHAR(10) NOT NULL,
    manager_name VARCHAR(150) NULL,
    store_type VARCHAR(20) NOT NULL,
    PRIMARY KEY (store_key),
    UNIQUE KEY uq_dim_store_source (source_store_id)
) ENGINE = InnoDB;

-- One row per source order item. Source order ID supports order counts and AOV.
-- Prices, discounts, and revenue are all denominated in Indian rupees (INR).
-- The discount is a line total. Unit price is not an additive measure.
CREATE TABLE fact_sales (
    sales_key BIGINT NOT NULL AUTO_INCREMENT,
    source_order_item_id INT NOT NULL,
    source_order_id INT NOT NULL,
    date_key INT NOT NULL,
    customer_key BIGINT NOT NULL,
    product_key BIGINT NOT NULL,
    store_key BIGINT NOT NULL,
    quantity_sold INT NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    discount_amount DECIMAL(12, 2) NOT NULL,
    total_revenue DECIMAL(20, 2) NOT NULL,
    PRIMARY KEY (sales_key),
    UNIQUE KEY uq_fact_sales_source_line (source_order_item_id),
    KEY ix_fact_sales_order (source_order_id),
    KEY ix_fact_sales_date (date_key),
    KEY ix_fact_sales_customer (customer_key),
    KEY ix_fact_sales_product (product_key),
    KEY ix_fact_sales_store (store_key),
    CONSTRAINT fk_fact_sales_date FOREIGN KEY (date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fact_sales_customer FOREIGN KEY (customer_key) REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_fact_sales_product FOREIGN KEY (product_key) REFERENCES dim_product (product_key),
    CONSTRAINT fk_fact_sales_store FOREIGN KEY (store_key) REFERENCES dim_store (store_key),
    CONSTRAINT ck_fact_sales_quantity CHECK (quantity_sold > 0),
    CONSTRAINT ck_fact_sales_unit_price CHECK (unit_price > 0),
    CONSTRAINT ck_fact_sales_discount CHECK (
        discount_amount >= 0 AND discount_amount <= quantity_sold * unit_price
    ),
    CONSTRAINT ck_fact_sales_revenue CHECK (
        total_revenue = quantity_sold * unit_price - discount_amount
    )
) ENGINE = InnoDB;
