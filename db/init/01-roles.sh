#!/bin/bash
# Runs once, on an empty volume, as the bootstrap superuser.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username postgres --dbname postgres \
  -v owner="$POSTGRES_OWNER_USER" -v owner_pw="$POSTGRES_OWNER_PASSWORD" \
  -v app="$POSTGRES_APP_USER" -v app_pw="$POSTGRES_APP_PASSWORD" \
  -v db="$POSTGRES_APP_DB" <<'SQL'
CREATE ROLE :"owner" LOGIN CREATEDB NOSUPERUSER PASSWORD :'owner_pw';
CREATE ROLE :"app" LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB PASSWORD :'app_pw';
CREATE DATABASE :"db" OWNER :"owner";
SQL
