import pytest

from yah import db


def test_migrations_are_named_by_date_and_time_and_unique():
    files = db.migration_files()
    assert files, "aucune migration"


def test_two_migrations_with_the_same_stamp_are_refused(tmp_path, monkeypatch):
    (tmp_path / "2026-12-18-1700_a.sql").write_text("")
    (tmp_path / "2026-12-18-1700_b.sql").write_text("")
    monkeypatch.setattr(db, "MIGRATIONS", tmp_path)
    with pytest.raises(RuntimeError, match="même date"):
        db.migration_files()


def test_badly_named_migration_is_refused(tmp_path, monkeypatch):
    (tmp_path / "init.sql").write_text("")
    monkeypatch.setattr(db, "MIGRATIONS", tmp_path)
    with pytest.raises(RuntimeError, match="mal nommée"):
        db.migration_files()
