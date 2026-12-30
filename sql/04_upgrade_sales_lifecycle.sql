-- Run once only on an existing installation created before order status
-- and ETL rejection tracking were added. Fresh installs already have both.
ALTER TABLE novamart_oltp.orders
    ADD COLUMN status ENUM('placed', 'cancelled', 'returned') NOT NULL DEFAULT 'placed';

ALTER TABLE novamart_oltp.stores
    MODIFY COLUMN city VARCHAR(100) NULL,
    MODIFY COLUMN manager_name VARCHAR(150) NULL;

ALTER TABLE novamart_dw.dim_store
    MODIFY COLUMN city VARCHAR(100) NULL,
    MODIFY COLUMN manager_name VARCHAR(150) NULL;

CREATE TABLE novamart_dw.etl_rejects (
    source_order_item_id INT NOT NULL,
    reason VARCHAR(255) NOT NULL,
    rejected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source_order_item_id)
) ENGINE = InnoDB;

CREATE TABLE novamart_dw.etl_run_metadata (
    pipeline_name VARCHAR(40) NOT NULL,
    last_success_at_utc DATETIME(6) NOT NULL,
    PRIMARY KEY (pipeline_name)
) ENGINE = InnoDB;
