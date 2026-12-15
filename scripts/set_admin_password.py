"""Set an existing administrator password without echoing it to the terminal."""
import getpass
import os
import sqlite3
import sys
from werkzeug.security import generate_password_hash

# Make the project root importable when this file is run directly from scripts/.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Importing app loads the local .env configuration used by the application.
import app as application
application.load_local_env()

username = sys.argv[1].strip() if len(sys.argv) > 1 else input("Admin username: ").strip()
password = getpass.getpass("New admin password: ")
confirmation = getpass.getpass("Confirm new password: ")
if len(password) < 12:
    raise SystemExit("Password must contain at least 12 characters.")
if password != confirmation:
    raise SystemExit("Passwords do not match.")
database = os.getenv("DATABASE_PATH", os.path.join(os.path.dirname(application.__file__), "instance", "borrowings.sqlite3"))
with sqlite3.connect(database) as connection:
    cursor = connection.execute("UPDATE admins SET password_hash=? WHERE username=?", (generate_password_hash(password), username))
    if cursor.rowcount != 1:
        raise SystemExit("Admin account not found; check ADMIN_USERNAME and database path.")
print("Admin password updated.")
