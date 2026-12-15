"""Create, verify, and restore SQLite copies without replacing existing files."""
import argparse
import os
import sqlite3
import sys
import tempfile
from pathlib import Path


TABLES = ("tools", "borrowings", "admins")


def _readonly_connection(path):
    file_path = Path(path).expanduser().resolve()
    if not file_path.is_file():
        raise FileNotFoundError(f"Database file not found: {file_path}")
    connection = sqlite3.connect(file_path.as_uri() + "?mode=ro", uri=True, timeout=30)
    connection.execute("PRAGMA query_only=ON")
    return connection


def inspect_database(path):
    """Check SQLite integrity and foreign keys; return row counts, never row data."""
    connection = _readonly_connection(path)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise sqlite3.DatabaseError(f"Integrity check failed: {result[0] if result else 'no result'}")
        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise sqlite3.DatabaseError(f"Foreign key check found {len(violations)} violation(s).")
        existing = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        required = {"tools", "borrowings"}
        if not required.issubset(existing):
            raise sqlite3.DatabaseError("Database is missing required tools/borrowings tables.")
        counts = {}
        for table in TABLES:
            if table in existing:
                counts[table] = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return {"integrity": "ok", "foreign_key_violations": 0, "rows": counts}
    finally:
        connection.close()


def _copy_to_new_file(source, destination):
    source_path = Path(source).expanduser().resolve()
    destination_path = Path(destination).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"Source database not found: {source_path}")
    if source_path == destination_path:
        raise ValueError("Source and destination must be different files.")
    if os.path.lexists(destination_path):
        raise FileExistsError(f"Destination already exists; refusing to overwrite: {destination_path}")

    inspect_database(source_path)
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination_path.name}.", suffix=".tmp", dir=destination_path.parent
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    try:
        os.chmod(temporary_path, 0o600)
        source_connection = _readonly_connection(source_path)
        destination_connection = sqlite3.connect(temporary_path, timeout=30)
        try:
            source_connection.backup(destination_connection)
        finally:
            destination_connection.close()
            source_connection.close()

        inspect_database(temporary_path)
        try:
            # Same-directory hard-link publication is atomic and never overwrites.
            os.link(temporary_path, destination_path)
        except FileExistsError:
            raise FileExistsError(f"Destination already exists; refusing to overwrite: {destination_path}")
        except OSError as exc:
            raise OSError(
                f"Could not safely publish {destination_path}; use a filesystem that supports hard links."
            ) from exc
        temporary_path.unlink()
        return inspect_database(destination_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def create_backup(source, destination):
    return _copy_to_new_file(source, destination)


def restore_backup(backup, destination):
    """Restore a verified backup into a new path; an existing target is never replaced."""
    inspect_database(backup)
    return _copy_to_new_file(backup, destination)


def _print_summary(path, summary):
    rows = " ".join(f"{table}={count}" for table, count in summary["rows"].items())
    print(f"integrity={summary['integrity']} foreign_key_violations=0 {rows} file={Path(path)}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup_parser = commands.add_parser("backup", help="make a consistent backup without overwriting files")
    backup_parser.add_argument("--source", required=True, help="source SQLite database")
    backup_parser.add_argument("--destination", required=True, help="new backup file path")
    verify_parser = commands.add_parser("verify", help="check integrity and foreign keys")
    verify_parser.add_argument("--database", required=True, help="database or backup file to check")
    restore_parser = commands.add_parser("restore", help="restore a backup to a new file path")
    restore_parser.add_argument("--backup", required=True, help="verified backup file")
    restore_parser.add_argument("--destination", required=True, help="new restore file path; must not exist")
    args = parser.parse_args(argv)

    try:
        if args.command == "backup":
            summary = create_backup(args.source, args.destination)
            _print_summary(args.destination, summary)
        elif args.command == "verify":
            summary = inspect_database(args.database)
            _print_summary(args.database, summary)
        else:
            summary = restore_backup(args.backup, args.destination)
            _print_summary(args.destination, summary)
        return 0
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
