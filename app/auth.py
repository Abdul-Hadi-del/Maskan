import secrets

from mysql.connector import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import get_connection


def create_user(full_name, email, phone, password, role):
    """Save a new user. Returns (True, None) or (False, error message)."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO users (full_name, email, password_hash, phone, role) "
            "VALUES (%s, %s, %s, %s, %s)",
            (full_name, email, generate_password_hash(password), phone, role),
        )
        user_id = cur.lastrowid

        if role == "agent":
            # License number is a placeholder until the agent adds the real one.
            cur.execute(
                "INSERT INTO agents (user_id, license_no) VALUES (%s, %s)",
                (user_id, f"PENDING-{user_id}"),
            )
        else:
            cur.execute("INSERT INTO clients (user_id) VALUES (%s)", (user_id,))

        conn.commit()
        return True, None
    except IntegrityError:
        conn.rollback()
        return False, f"This email is already registered as a {role}. Please log in."
    finally:
        cur.close()
        conn.close()

def check_login(email, password, role):
    """Return the user (dict) if email, password and role are correct, else None."""
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT user_id, full_name, password_hash, role, is_blocked, blocked_reason FROM users "
        "WHERE email = %s AND role = %s",
        (email, role),
    )
    user = cur.fetchone()
    cur.close()
    conn.close()

    if user and check_password_hash(user["password_hash"], password):
        return user
    return None


def get_agent_id(user_id):
    """The agents.agent_id that belongs to a logged-in user, or None."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT agent_id FROM agents WHERE user_id = %s", (user_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row[0] if row else None


def save_inquiry(property_id, name, email, phone, message, user_id=None):
    """Save a client's inquiry as a new lead. Returns (True, None) or (False, error)."""
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    try:
        client_id = None

        # 1. A logged-in client uses their own account.
        if user_id:
            cur.execute("SELECT client_id FROM clients WHERE user_id = %s", (user_id,))
            row = cur.fetchone()
            if row:
                client_id = row["client_id"]

        # 2. Otherwise find a client with this email, or create a new one.
        cur.execute("SELECT is_blocked FROM users WHERE email = %s", (email,))
        row = cur.fetchone()
        if row and row["is_blocked"]:
            return False, "This account has been blocked."
        if client_id is None:
            cur.execute(
                "SELECT c.client_id FROM users u JOIN clients c ON c.user_id = u.user_id "
                "WHERE u.email = %s AND u.role = 'client'",
                (email,),
            )
            row = cur.fetchone()

            if row:
                client_id = row["client_id"]
            else:
                # Guest: create a client account with a random, unusable password.
                cur.execute(
                    "INSERT INTO users (full_name, email, password_hash, phone, role) "
                    "VALUES (%s, %s, %s, %s, 'client')",
                    (name, email, generate_password_hash(secrets.token_hex(16)), phone),
                )
                new_user_id = cur.lastrowid
                cur.execute("INSERT INTO clients (user_id) VALUES (%s)", (new_user_id,))
                client_id = cur.lastrowid

        cur.execute(
            "INSERT INTO inquiries (property_id, client_id, message, status) "
            "VALUES (%s, %s, %s, 'New')",
            (property_id, client_id, message),
        )
        conn.commit()
        return True, None
    except Exception:
        conn.rollback()
        return False, "Something went wrong. Please try again."
    finally:
        cur.close()
        conn.close()