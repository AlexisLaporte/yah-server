#!/bin/sh
# Au premier démarrage de la base : le propriétaire, qui migre, et le rôle du service, qui n'a que les
# droits de yah/grants.py.
set -eu
psql -v ON_ERROR_STOP=1 -U postgres -v owner="$YAH_DB_OWNER_PASSWORD" -v app="$YAH_DB_APP_PASSWORD" <<'SQL'
CREATE ROLE yah_owner LOGIN PASSWORD :'owner';
CREATE ROLE yah_app LOGIN PASSWORD :'app';
CREATE DATABASE yah OWNER yah_owner;
REVOKE CONNECT ON DATABASE yah FROM PUBLIC;
GRANT CONNECT ON DATABASE yah TO yah_app;
SQL
