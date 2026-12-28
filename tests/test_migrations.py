import pytest

from yah import commons, db


def test_migrations_are_named_by_date_and_time_and_unique():
    for schema in (db.SPACE, commons.SCHEMA):
        assert db.migration_files(schema), "aucune migration"


def test_two_migrations_with_the_same_stamp_are_refused(tmp_path):
    (tmp_path / "2026-12-18-1700_a.sql").write_text("")
    (tmp_path / "2026-12-18-1700_b.sql").write_text("")
    with pytest.raises(RuntimeError, match="même date"):
        db.migration_files(db.Schema(tmp_path))


def test_badly_named_migration_is_refused(tmp_path):
    (tmp_path / "init.sql").write_text("")
    with pytest.raises(RuntimeError, match="mal nommée"):
        db.migration_files(db.Schema(tmp_path))


def test_the_service_does_not_compile_its_queries(app_client):
    """Une vue d'un rôle prenait deux secondes au lieu d'un dixième."""
    with app_client.app.state.pool.connection() as conn:
        assert conn.execute("SHOW jit").fetchone()["jit"] == "off"
