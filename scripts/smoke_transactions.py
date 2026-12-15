"""Run a borrow/return smoke flow against an automatically removed SQLite DB."""
import os
import secrets
import sqlite3
import sys
import tempfile
import uuid
from datetime import date, timedelta
from pathlib import Path


def main():
    project_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(project_root))
    with tempfile.TemporaryDirectory(prefix="perpustakaan-kampus-smoke-") as workdir:
        database = Path(workdir) / "smoke.sqlite3"
        admin_name = "smoke-" + uuid.uuid4().hex[:12]
        admin_password = secrets.token_urlsafe(24)
        os.environ.update({
            "DATABASE_PATH": str(database),
            "SECRET_KEY": secrets.token_urlsafe(48),
            "ADMIN_USERNAME": admin_name,
            "ADMIN_PASSWORD": admin_password,
        })

        # The environment is redirected before importing app, whose module-level
        # factory initializes a database as part of import.
        from app import create_app

        smoke_app = create_app({
            "TESTING": True,
            "DATABASE": str(database),
            "SECRET_KEY": os.environ["SECRET_KEY"],
            "ADMIN_USERNAME": admin_name,
            "ADMIN_PASSWORD": admin_password,
        })
        client = smoke_app.test_client()
        assert client.get("/login").status_code == 200
        with client.session_transaction() as session:
            csrf_token = session["csrf_token"]
        login = client.post("/login", data={
            "username": admin_name,
            "password": admin_password,
            "csrf_token": csrf_token,
        })
        assert login.status_code == 302, "smoke admin login failed"
        with client.session_transaction() as session:
            csrf_token = session["csrf_token"]

        borrow_date = date.today()
        identity = "SMOKE-" + uuid.uuid4().hex[:12]
        borrowed = client.post("/borrow", data={
            "csrf_token": csrf_token,
            "borrower_name": "CI Smoke Test",
            "borrower_identity": identity,
            "study_program": "CI Test",
            "purpose": "Automated deployment smoke test",
            "tool_id": "1",
            "quantity": "1",
            "borrow_date": borrow_date.isoformat(),
            "expected_return_date": (borrow_date + timedelta(days=1)).isoformat(),
        })
        assert borrowed.status_code == 302, "smoke borrowing failed"

        connection = sqlite3.connect(database)
        try:
            row = connection.execute(
                "SELECT id,status FROM borrowings WHERE borrower_identity=?", (identity,)
            ).fetchone()
            stock_after_borrow = connection.execute(
                "SELECT stock FROM tools WHERE id=1"
            ).fetchone()[0]
        finally:
            connection.close()
        assert row and row[1] == "Dipinjam", "smoke borrowing was not stored"
        assert stock_after_borrow == 4, "smoke borrowing did not decrement stock"

        returned = client.post(f"/activity/{row[0]}/return", data={"csrf_token": csrf_token})
        assert returned.status_code == 302, "smoke return failed"
        connection = sqlite3.connect(database)
        try:
            final_status, actual_return = connection.execute(
                "SELECT status,actual_return_date FROM borrowings WHERE id=?", (row[0],)
            ).fetchone()
            stock_after_return = connection.execute(
                "SELECT stock FROM tools WHERE id=1"
            ).fetchone()[0]
        finally:
            connection.close()
        assert final_status == "Dikembalikan" and actual_return, "smoke return was not stored"
        assert stock_after_return == 5, "smoke return did not restore stock"

    assert not database.exists(), "smoke database was not cleaned up"
    print("transaction smoke test passed; isolated SQLite database removed")


if __name__ == "__main__":
    main()
