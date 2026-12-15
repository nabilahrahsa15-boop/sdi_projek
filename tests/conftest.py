import os
import tempfile
from pathlib import Path

import pytest

# Import-time app creation, if added later, must stay inside a disposable path.
_TEST_DATABASE_ROOT = tempfile.TemporaryDirectory(prefix="alat-kampus-pytest-")
os.environ["DATABASE_PATH"] = str(Path(_TEST_DATABASE_ROOT.name) / "module-import.sqlite3")

from app import create_app

@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING":True,"SECRET_KEY":"test","DATABASE":str(tmp_path/"test.sqlite3"),"ADMIN_USERNAME":"admin","ADMIN_PASSWORD":"test-password"})
@pytest.fixture
def client(app):
    client=app.test_client()
    with client.session_transaction() as session:
        session["admin_id"]=1
        session["admin_username"]="admin"
        session["csrf_token"]="test-csrf"
    return client
