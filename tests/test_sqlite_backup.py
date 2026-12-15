import sqlite3
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sqlite_backup.py"


def make_database(path):
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript("""
            CREATE TABLE tools(id INTEGER PRIMARY KEY, name TEXT NOT NULL, stock INTEGER NOT NULL);
            CREATE TABLE borrowings(id INTEGER PRIMARY KEY, tool_id INTEGER NOT NULL REFERENCES tools(id), borrower TEXT NOT NULL);
            CREATE TABLE admins(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL);
            INSERT INTO tools VALUES(1,'Laptop',5);
            INSERT INTO tools VALUES(2,'Kamera',2);
            INSERT INTO borrowings VALUES(1,1,'Data uji');
            INSERT INTO admins VALUES(1,'admin-test');
        """)
    finally:
        connection.close()


def run_script(*arguments):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, arguments)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )


def counts(path):
    connection = sqlite3.connect(path)
    try:
        return tuple(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                     for table in ("tools", "borrowings", "admins"))
    finally:
        connection.close()


def test_backup_verify_restore_round_trip(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backups" / "snapshot.sqlite3"
    restored = tmp_path / "restored.sqlite3"
    make_database(source)
    source_counts = counts(source)
    source_bytes = source.read_bytes()

    created = run_script("backup", "--source", source, "--destination", backup)
    assert created.returncode == 0, created.stderr
    verified = run_script("verify", "--database", backup)
    assert verified.returncode == 0 and "integrity=ok" in verified.stdout

    recovery = run_script("restore", "--backup", backup, "--destination", restored)
    assert recovery.returncode == 0, recovery.stderr
    assert counts(source) == source_counts == counts(backup) == counts(restored)
    assert source.read_bytes() == source_bytes
    assert run_script("verify", "--database", restored).returncode == 0


def test_backup_and_restore_refuse_to_overwrite_existing_files(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    make_database(source)
    assert run_script("backup", "--source", source, "--destination", backup).returncode == 0

    backup_before = backup.read_bytes()
    refused_backup = run_script("backup", "--source", source, "--destination", backup)
    assert refused_backup.returncode != 0
    assert backup.read_bytes() == backup_before

    restore_target = tmp_path / "existing.sqlite3"
    sentinel = b"preserve this pre-existing file"
    restore_target.write_bytes(sentinel)
    refused_restore = run_script("restore", "--backup", backup, "--destination", restore_target)
    assert refused_restore.returncode != 0
    assert restore_target.read_bytes() == sentinel


def test_restore_rejects_corrupt_backup_without_creating_destination(tmp_path):
    backup = tmp_path / "corrupt.sqlite3"
    destination = tmp_path / "must-not-exist.sqlite3"
    backup.write_bytes(b"not a SQLite database")

    refused = run_script("restore", "--backup", backup, "--destination", destination)
    assert refused.returncode != 0
    assert not destination.exists()
