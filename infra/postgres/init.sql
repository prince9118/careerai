-- Runs once when the Postgres container is first created.
-- Extensions and the cp_app group role are created by Alembic migrations; this script only
-- creates the non-owner LOGIN role the API uses (so RLS policies apply to it).
-- Local development credentials only. In production, create the login role with a strong
-- password through your provider and set CP_DB_APP_LOGIN_ROLE.
CREATE ROLE careerpilot_app LOGIN PASSWORD 'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
