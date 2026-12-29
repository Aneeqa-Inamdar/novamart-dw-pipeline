-- Phase 1 | Read-only checks for the live operational database.
-- Run this file in MySQL Workbench after creating novamart_oltp.

-- Expected: categories, customers, order_items, orders, products, stores.
SHOW TABLES FROM novamart_oltp;

-- Expected: six primary keys and a unique constraint on categories.
SELECT table_name, constraint_type, constraint_name
FROM information_schema.table_constraints
WHERE table_schema = 'novamart_oltp'
  AND constraint_type IN ('PRIMARY KEY', 'UNIQUE')
ORDER BY table_name, constraint_type, constraint_name;

-- Expected: five foreign keys, with their source and target columns.
SELECT table_name AS child_table,
       column_name AS child_column,
       referenced_table_name AS parent_table,
       referenced_column_name AS parent_column
FROM information_schema.key_column_usage
WHERE table_schema = 'novamart_oltp'
  AND referenced_table_schema = 'novamart_oltp'
ORDER BY child_table, child_column;

-- Expected: six CHECK constraints, all enforced.
SELECT table_name, constraint_name, enforced
FROM information_schema.table_constraints
WHERE table_schema = 'novamart_oltp'
  AND constraint_type = 'CHECK'
ORDER BY table_name, constraint_name;
