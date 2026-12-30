-- Phase 1 | Operational database (OLTP)
-- Creates the six source tables that store NovaMart orders and catalog data.
-- All monetary amounts are denominated in Indian rupees (INR).
-- Run once on a server where novamart_oltp does not already exist.
-- After creation, run verify_oltp.sql to inspect the tables and constraints.
CREATE DATABASE novamart_oltp
    CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE novamart_oltp;

-- Catalog: one category can contain many products.
CREATE TABLE categories (
    category_id INT NOT NULL AUTO_INCREMENT,
    category_name VARCHAR(100) NOT NULL,
    PRIMARY KEY (category_id),
    UNIQUE KEY uq_categories_name (category_name)
) ENGINE = InnoDB;

CREATE TABLE products (
    product_id INT NOT NULL AUTO_INCREMENT,
    product_name VARCHAR(150) NOT NULL,
    category_id INT NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    PRIMARY KEY (product_id),
    CONSTRAINT fk_products_category FOREIGN KEY (category_id)
        REFERENCES categories (category_id),
    CONSTRAINT ck_products_unit_price CHECK (unit_price > 0)
) ENGINE = InnoDB;

-- Customers and stores are independent of individual orders.
CREATE TABLE customers (
    customer_id INT NOT NULL AUTO_INCREMENT,
    full_name VARCHAR(150) NOT NULL,
    -- Missing emails and repeated source identities are intentional ETL inputs.
    email VARCHAR(254) NULL,
    city VARCHAR(100) NOT NULL,
    loyalty_tier VARCHAR(20) NOT NULL,
    signup_date DATE NOT NULL,
    PRIMARY KEY (customer_id)
) ENGINE = InnoDB;

CREATE TABLE stores (
    store_id INT NOT NULL AUTO_INCREMENT,
    store_name VARCHAR(120) NOT NULL,
    city VARCHAR(100) NULL,
    region VARCHAR(10) NOT NULL,
    manager_name VARCHAR(150) NULL,
    store_type VARCHAR(20) NOT NULL,
    PRIMARY KEY (store_id),
    CONSTRAINT ck_stores_region CHECK (region IN ('North', 'South', 'East', 'West')),
    CONSTRAINT ck_stores_type CHECK (store_type IN ('Flagship', 'Express', 'Online'))
) ENGINE = InnoDB;

-- Order header: one customer and one store per order.
CREATE TABLE orders (
    order_id INT NOT NULL AUTO_INCREMENT,
    customer_id INT NOT NULL,
    store_id INT NOT NULL,
    order_date DATE NOT NULL,
    status ENUM('placed', 'cancelled', 'returned') NOT NULL DEFAULT 'placed',
    PRIMARY KEY (order_id),
    KEY ix_orders_date (order_date),
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id)
        REFERENCES customers (customer_id),
    CONSTRAINT fk_orders_store FOREIGN KEY (store_id)
        REFERENCES stores (store_id)
) ENGINE = InnoDB;

-- Order detail: one product per line, with the price recorded at sale time.
CREATE TABLE order_items (
    order_item_id INT NOT NULL AUTO_INCREMENT,
    order_id INT NOT NULL,
    product_id INT NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    -- Discount applies to the entire line. Negative values are cleaned by ETL.
    discount_amount DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
    PRIMARY KEY (order_item_id),
    CONSTRAINT fk_order_items_order FOREIGN KEY (order_id)
        REFERENCES orders (order_id),
    CONSTRAINT fk_order_items_product FOREIGN KEY (product_id)
        REFERENCES products (product_id),
    CONSTRAINT ck_order_items_quantity CHECK (quantity > 0),
    CONSTRAINT ck_order_items_unit_price CHECK (unit_price > 0),
    CONSTRAINT ck_order_items_discount_max CHECK (discount_amount <= quantity * unit_price)
) ENGINE = InnoDB;
