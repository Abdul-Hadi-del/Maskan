"""Creates the admin account. Run once:

    venv\\Scripts\\python.exe make_admin.py
"""
import getpass

from werkzeug.security import generate_password_hash

from app.admin import ensure_schema
from app.db import get_connection

ensure_schema()
name = input("Admin name: ").strip() or "Maskan Admin"
email = input("Admin email: ").strip().lower()
password = getpass.getpass("Admin password (min 8 characters): ")
if "@" not in email or len(password) < 8:
    raise SystemExit("Need a valid email and a password of at least 8 characters.")

conn = get_connection()
cur = conn.cursor()
cur.execute("SELECT user_id FROM users WHERE email = %s", (email,))
if cur.fetchone():
    raise SystemExit("That email is already used by another account. Use a different one.")
cur.execute(
    "INSERT INTO users (full_name, email, password_hash, phone, role) VALUES (%s,%s,%s,'','admin')",
    (name, email, generate_password_hash(password)))
conn.commit()
print(f"Admin created. Log in at http://127.0.0.1:5000/admin/login with {email}")
