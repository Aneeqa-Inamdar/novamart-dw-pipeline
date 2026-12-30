-- Disposable local Compose accounts. The database port is not published.
CREATE USER 'novamart_etl'@'%' IDENTIFIED BY 'novamart-local-etl';
CREATE USER 'novamart_report'@'%' IDENTIFIED BY 'novamart-local-report';
GRANT SELECT, INSERT ON novamart_oltp.* TO 'novamart_etl'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON novamart_dw.* TO 'novamart_etl'@'%';
GRANT SELECT ON novamart_dw.* TO 'novamart_report'@'%';
