#!/usr/bin/env bash
# Runs once, when the app-db volume is first created.
# One Postgres server, three databases: each service gets its own DB and its own
# login, and cannot connect to another service's database.
set -euo pipefail

create_service_db() {
  local db="$1" user="$2" password="$3"
  echo "Creating database ${db} owned by ${user}"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<-SQL
    CREATE ROLE ${user} LOGIN PASSWORD '${password}';
    CREATE DATABASE ${db} OWNER ${user};
    REVOKE ALL ON DATABASE ${db} FROM PUBLIC;
    GRANT ALL ON DATABASE ${db} TO ${user};
SQL
}

create_service_db flights_db  flights_svc  "${FLIGHTS_DB_PASSWORD}"
create_service_db hotels_db   hotels_svc   "${HOTELS_DB_PASSWORD}"
create_service_db bookings_db bookings_svc "${BOOKINGS_DB_PASSWORD}"
