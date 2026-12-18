from zipfile import ZipFile

import pytest

from mvp.ingest.manifest import validate_archive
from mvp.ingest.store import SCHEMA, connection


@pytest.mark.parametrize("name", ["../document.pdf", "data//document.pdf", "C:/document.pdf", "folder\\document.pdf"])
def test_unsafe_zip_member_is_rejected(tmp_path, name):
    path = tmp_path / "example.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr(name.replace("\\", "/"), "test")
    if "\\" in name:
        path.write_bytes(path.read_bytes().replace(name.replace("\\", "/").encode(), name.encode()))
    with ZipFile(path) as archive, pytest.raises(ValueError):
        validate_archive(archive)


def test_safe_archive_member(tmp_path):
    path = tmp_path / "example.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("documentos/D001.txt", "test")
    with ZipFile(path) as archive:
        assert validate_archive(archive) == {"documentos/D001.txt"}


def test_query_connection_is_read_only(tmp_path):
    import sqlite3
    base = tmp_path / "demo.db"
    with connection(base, read_only=False) as db:
        db.executescript(SCHEMA)
    with connection(base) as db:
        assert db.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError):
            db.execute("CREATE TABLE fixture_only(row TEXT)")
    with connection(base) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='fixture_only'").fetchone()


def test_irregular_csv_rows_are_counted_without_coercion():
    from mvp.ingest.loaders import table_profile

    sample = b"ESPECIE,VOLUMEN,UNIDAD\nTilapia,1,kg\n,2,kg\nResiduos, mixtos,3,kg\n"
    result = table_profile(sample, "csv")
    assert result["rows"] == 2
    assert result["rows_seen"] == 3
    assert result["irregular_rows"] == 1
    assert result["irregular_line_examples"] == [4]
    assert result["missing_cells"] == 1
