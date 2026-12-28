-- Step 13-1: a database user that can ONLY READ the 4 facts tables
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'caddie_ro') THEN
        CREATE ROLE caddie_ro LOGIN PASSWORD 'caddie_ro';
    END IF;
END $$;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM caddie_ro;
GRANT CONNECT ON DATABASE caddie TO caddie_ro;
GRANT USAGE ON SCHEMA public TO caddie_ro;
GRANT SELECT ON course, tee_set, hole, climate_norm TO caddie_ro;

-- even if something slips through: every transaction is read-only, max 3 seconds
ALTER ROLE caddie_ro SET default_transaction_read_only = on;
ALTER ROLE caddie_ro SET statement_timeout = '3s';