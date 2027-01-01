import psycopg
import pytest
from fastapi.testclient import TestClient

from yah.db import migrate
from yah import cli, grants
from conftest import make_app


def test_app_role_has_exactly_the_declared_rights(database):
    with psycopg.connect(database) as conn:
        assert grants.check(conn, "yah_app") == (set(), set())


def test_app_role_does_no_ddl_and_cannot_rewrite_history(app_database, machines):
    with psycopg.connect(app_database, autocommit=True) as conn:
        for statement in ("CREATE TABLE x (a int)", "UPDATE documents SET body = 'x'", "DELETE FROM documents",
                          "UPDATE machines SET revoked_at = NULL", "INSERT INTO schema_migrations (name) VALUES ('x')"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(statement)


def test_service_refuses_to_start_under_the_owner(database):
    with pytest.raises(RuntimeError, match="pas un rôle applicatif"):
        with TestClient(make_app(database)):
            pass


def test_service_refuses_to_start_behind_its_migrations(database, app_database):
    with psycopg.connect(database) as conn:
        conn.execute("DELETE FROM schema_migrations")
    with pytest.raises(RuntimeError, match="migrations en retard"):
        with TestClient(make_app(app_database)):
            pass


def test_migrate_restores_rights_wiped_by_another_gesture(database, app_client, monkeypatch):
    assert app_client.get("/health").json() == {"status": "ok", "checks": {"base": {"ok": True}, "droits": {"ok": True}}}
    with psycopg.connect(database) as conn:
        conn.execute("REVOKE ALL ON documents FROM yah_app")
        conn.execute("GRANT UPDATE ON documents TO yah_app")
    sick = app_client.get("/health")
    assert sick.status_code == 503 and sick.json()["checks"]["droits"]["ok"] is False
    monkeypatch.setenv("YAH_MIGRATION_DATABASE_URL", database)
    monkeypatch.setenv("YAH_APP_ROLE", "yah_app")
    cli.main(["migrate"])
    assert app_client.get("/health").status_code == 200


def test_every_table_declares_its_rights(database):
    with psycopg.connect(database) as conn, conn.transaction():
        conn.execute("CREATE TABLE nouvelle (a int)")
        with pytest.raises(RuntimeError, match="nouvelle"):
            grants.apply(conn, "yah_app")


def test_an_earlier_version_comes_back_on_a_newer_base(database, app_client):
    with psycopg.connect(database, autocommit=True) as conn:
        conn.execute("CREATE TABLE nouvelle (a int, b int)")
        conn.execute("GRANT SELECT, INSERT (a) ON nouvelle TO yah_app")
        # Une table inconnue sans migration plus récente : un oubli, refusé ; une ancienne, d'un autre nom, n'y change rien.
        conn.execute("INSERT INTO schema_migrations (name) VALUES ('2020-01-01-0000_ancienne.sql')")
        with pytest.raises(RuntimeError, match="nouvelle"):
            migrate(conn, "yah_app")
        assert app_client.get("/health").status_code == 503
        conn.execute("INSERT INTO schema_migrations (name) VALUES ('2099-01-01-0000_nouvelle.sql')")
        assert migrate(conn, "yah_app") == []
        assert app_client.get("/health").status_code == 200
        assert conn.execute("SELECT has_any_column_privilege('yah_app', 'nouvelle', 'SELECT, INSERT')").fetchone()[0] is False
