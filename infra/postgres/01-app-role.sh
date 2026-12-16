#!/bin/sh
# Creates the non-superuser role the API and workers connect as, so Row-Level Security applies.
# Tables are created by migrations running as POSTGRES_USER; default privileges grant access.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
CREATE ROLE ${APP_DB_USER:-app_user} LOGIN PASSWORD '${APP_DB_PASSWORD:-app_user}';
GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO ${APP_DB_USER:-app_user};
GRANT USAGE ON SCHEMA public TO ${APP_DB_USER:-app_user};
ALTER DEFAULT PRIVILEGES FOR ROLE ${POSTGRES_USER} IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ${APP_DB_USER:-app_user};
ALTER DEFAULT PRIVILEGES FOR ROLE ${POSTGRES_USER} IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO ${APP_DB_USER:-app_user};
SQL
