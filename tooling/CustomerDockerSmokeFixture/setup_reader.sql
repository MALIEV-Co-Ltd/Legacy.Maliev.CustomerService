\getenv reader_password CUSTOMER_SMOKE_READER_PASSWORD
CREATE ROLE customer_smoke_reader LOGIN PASSWORD :'reader_password';
GRANT CONNECT ON DATABASE customer_smoke TO customer_smoke_reader;
GRANT USAGE ON SCHEMA public TO customer_smoke_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO customer_smoke_reader;
ALTER ROLE customer_smoke_reader SET default_transaction_read_only = on;
