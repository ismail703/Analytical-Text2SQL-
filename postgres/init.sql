CREATE DATABASE chat_history;
CREATE ROLE pharmacy_readonly LOGIN PASSWORD 'pharmacy_readonly_dev';
ALTER ROLE pharmacy_readonly SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE pharmacy TO pharmacy_readonly;
GRANT CONNECT ON DATABASE chat_history TO postgres;
