import psycopg
import pytest
from fastapi.testclient import TestClient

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
