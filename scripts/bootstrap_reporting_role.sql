\set ON_ERROR_STOP on
-- Explicit administrator operation, AFTER Django migrations. Never an image-init hook.
-- Supply REPORTING_DB_PASSWORD in the psql process environment, not on its command line.
\getenv reporting_password REPORTING_DB_PASSWORD
BEGIN;
SELECT 'CREATE ROLE careplan_reporting LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'careplan_reporting') \gexec
-- Refuse to repurpose a privileged or application-owned identity.
DO $$
BEGIN
 IF EXISTS (SELECT FROM pg_roles WHERE rolname='careplan_reporting'
   AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls OR rolinherit))
 OR EXISTS (SELECT FROM pg_auth_members WHERE member='careplan_reporting'::regrole)
 OR EXISTS (SELECT FROM pg_class WHERE relowner='careplan_reporting'::regrole)
 OR EXISTS (SELECT FROM pg_database WHERE datdba='careplan_reporting'::regrole)
 THEN RAISE EXCEPTION 'Refusing privileged reporting identity'; END IF;
END $$;
ALTER ROLE careplan_reporting PASSWORD :'reporting_password';
ALTER ROLE careplan_reporting SET default_transaction_read_only = on;
ALTER ROLE careplan_reporting SET statement_timeout = '10s';
ALTER ROLE careplan_reporting SET search_path = pg_catalog, public;
SELECT format('GRANT CONNECT ON DATABASE %I TO careplan_reporting', current_database()) \gexec
GRANT USAGE ON SCHEMA public TO careplan_reporting;
GRANT SELECT (status, created_at, updated_at, manual_retry_count)
 ON public.careplans_careplan TO careplan_reporting;
-- PostgreSQL grants are additive. Fail closed on PUBLIC/inherited/direct excess grants;
-- do not revoke or change any existing application's privileges.
DO $$
DECLARE r record;
BEGIN
 IF has_database_privilege('careplan_reporting', current_database(), 'CREATE')
 OR EXISTS (SELECT FROM pg_namespace WHERE nspname !~ '^pg_' AND nspname <> 'information_schema'
   AND has_schema_privilege('careplan_reporting', oid, 'CREATE'))
 THEN RAISE EXCEPTION 'Unsafe effective database/schema privileges'; END IF;
 FOR r IN SELECT c.oid, n.nspname, c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE c.relkind IN ('r','p','v','m','f','S') AND n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
 LOOP
   IF r.nspname='public' AND r.relname='careplans_careplan' THEN
     IF has_table_privilege('careplan_reporting', r.oid, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
       OR EXISTS (SELECT FROM pg_attribute a WHERE a.attrelid=r.oid AND a.attnum>0 AND NOT a.attisdropped
         AND ((a.attname NOT IN ('status','created_at','updated_at','manual_retry_count')
              AND has_column_privilege('careplan_reporting',r.oid,a.attnum,'SELECT'))
           OR has_column_privilege('careplan_reporting',r.oid,a.attnum,'INSERT,UPDATE,REFERENCES')))
     THEN RAISE EXCEPTION 'Unsafe CarePlan effective privileges'; END IF;
   ELSIF r.oid IN (SELECT oid FROM pg_class WHERE relkind='S') THEN
     IF has_sequence_privilege('careplan_reporting',r.oid,'USAGE,SELECT,UPDATE')
     THEN RAISE EXCEPTION 'Unsafe sequence privileges'; END IF;
   ELSIF has_any_column_privilege('careplan_reporting', r.oid, 'SELECT,INSERT,UPDATE,REFERENCES')
     OR has_table_privilege('careplan_reporting',r.oid,'DELETE,TRUNCATE,TRIGGER')
   THEN RAISE EXCEPTION 'Unsafe unrelated relation privileges'; END IF;
 END LOOP;
 IF EXISTS (SELECT FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname !~ '^pg_' AND n.nspname <> 'information_schema' AND p.prosecdef
    AND has_function_privilege('careplan_reporting',p.oid,'EXECUTE'))
 THEN RAISE EXCEPTION 'Review accessible security-definer functions before provisioning'; END IF;
END $$;
COMMIT;
