-- Additions for the hosted public demo. Apply once, as the database owner, after
-- rag_demo/schema.sql and in a database used by nothing else. Not auto-executed.

-- Visitor accounts are anonymous and expire. The sample owner never does.
ALTER TABLE rag_demo.accounts ADD COLUMN expires bigint;
INSERT INTO rag_demo.accounts (id, username, password_hash)
    VALUES ('00000000-0000-4000-8000-000000000001', 'samples', '!');

-- Daily counters. "scope" is a counter name, or a name plus a keyed visitor hash.
CREATE TABLE rag_demo.usage (
    day date NOT NULL,
    scope varchar(80) NOT NULL,
    used integer NOT NULL CHECK (used >= 0),
    PRIMARY KEY (day, scope)
);
GRANT SELECT, INSERT, UPDATE ON rag_demo.usage TO rag_app;

-- rag_app cannot delete accounts. This function removes expired visitors only, and
-- sets rag.owner for each one so that the forced row-level security still applies.
CREATE FUNCTION rag_demo.purge_expired() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    visitor uuid;
    removed integer := 0;
    previous text := current_setting('rag.owner', true);
BEGIN
    FOR visitor IN
        SELECT id FROM rag_demo.accounts
        WHERE expires <= extract(epoch FROM now())
        ORDER BY expires LIMIT 200 FOR UPDATE SKIP LOCKED
    LOOP
        PERFORM set_config('rag.owner', visitor::text, true);
        DELETE FROM rag_demo.documents WHERE owner_id = visitor;
        DELETE FROM rag_demo.accounts WHERE id = visitor;
        removed := removed + 1;
    END LOOP;
    PERFORM set_config('rag.owner', coalesce(previous, ''), true);
    DELETE FROM rag_demo.usage WHERE day < current_date - 7;
    RETURN removed;
END $$;
REVOKE ALL ON FUNCTION rag_demo.purge_expired() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION rag_demo.purge_expired() TO rag_app;
