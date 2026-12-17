"""Admin tools: database upgrade, users, listings, reports and license checks."""
from mysql.connector import IntegrityError

from app.db import get_connection


def _q(sql, args=None, one=False, commit=False):
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(sql, args or ())
        if commit:
            conn.commit()
            return cur.rowcount
        return cur.fetchone() if one else cur.fetchall()
    finally:
        cur.close()
        conn.close()


def ensure_schema():
    """Add what the admin features need. Safe to run on every start."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SHOW COLUMNS FROM users LIKE 'is_blocked'")
        if cur.fetchone() is None:
            cur.execute("ALTER TABLE users "
                        "ADD COLUMN is_blocked TINYINT(1) NOT NULL DEFAULT 0, "
                        "ADD COLUMN blocked_reason VARCHAR(255) NULL, "
                        "ADD COLUMN blocked_at TIMESTAMP NULL DEFAULT NULL")
        cur.execute("SHOW COLUMNS FROM users LIKE 'role'")
        col = cur.fetchone()
        if col and "admin" not in str(col[1]):
            cur.execute("ALTER TABLE users MODIFY role ENUM('client','agent','admin') NOT NULL")

        cur.execute("SHOW COLUMNS FROM properties LIKE 'status'")
        col = cur.fetchone()
        if col and "hidden" not in str(col[1]):
            cur.execute("ALTER TABLE properties MODIFY status "
                        "ENUM('available','sold','rented','hidden') NOT NULL DEFAULT 'available'")

        cur.execute("SHOW COLUMNS FROM agents LIKE 'license_verified'")
        if cur.fetchone() is None:
            cur.execute("ALTER TABLE agents "
                        "ADD COLUMN license_verified TINYINT(1) NOT NULL DEFAULT 0, "
                        "ADD COLUMN license_note VARCHAR(200) NULL")

        cur.execute(
            "CREATE TABLE IF NOT EXISTS reports ("
            " report_id INT AUTO_INCREMENT PRIMARY KEY,"
            " property_id INT NOT NULL,"
            " reporter_user_id INT NULL,"
            " reporter_email VARCHAR(150) NULL,"
            " reason VARCHAR(60) NOT NULL,"
            " details VARCHAR(500) NULL,"
            " status ENUM('Open','Resolved','Dismissed') NOT NULL DEFAULT 'Open',"
            " created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,"
            " FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE)")
        cur.execute("SHOW COLUMNS FROM users LIKE 'email_verified'")
        if cur.fetchone() is None:
            cur.execute("ALTER TABLE users ADD COLUMN email_verified TINYINT(1) NOT NULL DEFAULT 0")
            cur.execute("UPDATE users SET email_verified = 1")  # accounts that already exist

        cur.execute(
            "CREATE TABLE IF NOT EXISTS email_tokens ("
            " token_id INT AUTO_INCREMENT PRIMARY KEY,"
            " token_hash CHAR(64) NOT NULL,"
            " user_id INT NOT NULL,"
            " purpose VARCHAR(20) NOT NULL,"
            " expires_at DATETIME NOT NULL,"
            " used TINYINT(1) NOT NULL DEFAULT 0,"
            " INDEX (token_hash))")
        cur.execute(
            "CREATE TABLE IF NOT EXISTS property_photos ("
            " photo_id INT AUTO_INCREMENT PRIMARY KEY,"
            " property_id INT NOT NULL,"
            " filename VARCHAR(255) NOT NULL,"
            " created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,"
            " FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE)")
        cur.execute(
            "CREATE TABLE IF NOT EXISTS favorites ("
            " user_id INT NOT NULL,"
            " property_id INT NOT NULL,"
            " created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,"
            " PRIMARY KEY (user_id, property_id),"
            " FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,"
            " FOREIGN KEY (property_id) REFERENCES properties(property_id) ON DELETE CASCADE)")
        cur.execute(
            "CREATE TABLE IF NOT EXISTS admin_log ("
            " log_id INT AUTO_INCREMENT PRIMARY KEY,"
            " admin_id INT NULL,"
            " admin_name VARCHAR(100) NOT NULL,"
            " action VARCHAR(60) NOT NULL,"
            " target VARCHAR(255) NULL,"
            " detail VARCHAR(255) NULL,"
            " created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
        conn.commit()
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------- activity log
def log_action(admin_id, admin_name, action, target=None, detail=None):
    try:
        _q("INSERT INTO admin_log (admin_id, admin_name, action, target, detail) VALUES (%s,%s,%s,%s,%s)",
           (admin_id, admin_name, action, (target or "")[:255], (detail or "")[:255] or None), commit=True)
    except Exception as exc:  # the log must never break an admin action
        print("Could not write admin log:", exc)


def list_log(search=""):
    sql = "SELECT admin_name, action, target, detail, created_at FROM admin_log "
    args = []
    if search:
        sql += "WHERE action LIKE %s OR target LIKE %s OR detail LIKE %s OR admin_name LIKE %s "
        args = [f"%{search}%"] * 4
    rows = _q(sql + "ORDER BY created_at DESC, log_id DESC LIMIT 300", args)
    for r in rows:
        r["when"] = r["created_at"].strftime("%d %b %Y, %I:%M %p")
    return rows


def user_label(user_id):
    r = _q("SELECT full_name, email, role FROM users WHERE user_id = %s", (user_id,), one=True)
    return f"{r['full_name']} ({r['role']}, {r['email']})" if r else f"user #{user_id}"


def property_label(property_id):
    r = _q("SELECT title FROM properties WHERE property_id = %s", (property_id,), one=True)
    return f"{r['title']} (#{property_id})" if r else f"property #{property_id}"


def agent_label(agent_id):
    r = _q("SELECT u.full_name, u.email, a.license_no FROM agents a JOIN users u ON a.user_id = u.user_id "
           "WHERE a.agent_id = %s", (agent_id,), one=True)
    return f"{r['full_name']} ({r['email']}), license {r['license_no']}" if r else f"agent #{agent_id}"


def report_label(report_id):
    r = _q("SELECT p.title, r.reason FROM reports r JOIN properties p ON r.property_id = p.property_id "
           "WHERE r.report_id = %s", (report_id,), one=True)
    return (f"{r['title']}", r["reason"]) if r else (f"report #{report_id}", None)


# ---------------------------------------------------------------- stats
def get_stats():
    return _q(
        "SELECT "
        "(SELECT COUNT(*) FROM users WHERE role = 'agent') AS agents, "
        "(SELECT COUNT(*) FROM users WHERE role = 'client') AS clients, "
        "(SELECT COUNT(*) FROM users WHERE is_blocked = 1) AS blocked, "
        "(SELECT COUNT(*) FROM properties WHERE status <> 'hidden') AS properties, "
        "(SELECT COUNT(*) FROM properties WHERE status = 'hidden') AS hidden, "
        "(SELECT COUNT(*) FROM agents WHERE license_verified = 0) AS unverified, "
        "(SELECT COUNT(*) FROM agents WHERE license_verified = 0 "
        "   AND license_no NOT LIKE 'PENDING-%' AND license_no NOT LIKE 'DEMO-%') AS to_review, "
        "(SELECT COUNT(*) FROM reports WHERE status = 'Open') AS open_reports, "
        "(SELECT COUNT(*) FROM users WHERE role <> 'admin' "
        " AND created_at >= NOW() - INTERVAL 7 DAY) AS new_week", one=True)


# ---------------------------------------------------------------- users
def list_users(role="", search=""):
    sql = (
        "SELECT u.user_id, u.full_name, u.email, u.phone, u.role, u.created_at, "
        "u.is_blocked, u.blocked_reason, u.email_verified, a.license_no, a.license_verified, "
        "(SELECT COUNT(*) FROM properties p WHERE p.agent_id = a.agent_id) AS listings, "
        "(SELECT COUNT(*) FROM inquiries i WHERE i.client_id = c.client_id) AS inquiries "
        "FROM users u "
        "LEFT JOIN agents a ON a.user_id = u.user_id "
        "LEFT JOIN clients c ON c.user_id = u.user_id "
        "WHERE u.role <> 'admin' "
    )
    args = []
    if role == "blocked":
        sql += "AND u.is_blocked = 1 "
    elif role == "unverified":
        sql += "AND a.license_verified = 0 "
    elif role == "new":
        sql += "AND u.created_at >= NOW() - INTERVAL 7 DAY "
    elif role in ("agent", "client"):
        sql += "AND u.role = %s "
        args.append(role)
    if search:
        sql += "AND (u.full_name LIKE %s OR u.email LIKE %s OR u.phone LIKE %s) "
        like = f"%{search}%"
        args += [like, like, like]
    sql += "ORDER BY u.is_blocked DESC, u.created_at DESC LIMIT 300"
    rows = _q(sql, args)
    for r in rows:
        r["joined"] = r["created_at"].strftime("%d %b %Y") if r["created_at"] else "-"
        r["unverified"] = r["role"] == "agent" and not r["license_verified"]
    return rows


def set_blocked(user_id, blocked, reason=None):
    if blocked:
        return _q("UPDATE users SET is_blocked = 1, blocked_reason = %s, blocked_at = NOW() "
                  "WHERE user_id = %s AND role <> 'admin'", (reason, user_id), commit=True) > 0
    return _q("UPDATE users SET is_blocked = 0, blocked_reason = NULL, blocked_at = NULL "
              "WHERE user_id = %s", (user_id,), commit=True) > 0


def get_account_state(user_id):
    return _q("SELECT is_blocked, blocked_reason, email_verified, role FROM users WHERE user_id = %s",
              (user_id,), one=True)


# ---------------------------------------------------------------- listings
def list_listings(search="", city="", status=""):
    sql = ("SELECT p.property_id, p.title, p.property_type, p.purpose, p.price, p.status, "
           "p.created_at, c.city_name, u.full_name AS agent, u.user_id AS agent_user, "
           "u.is_blocked AS agent_blocked, a.license_verified, "
           "(SELECT COUNT(*) FROM reports r WHERE r.property_id = p.property_id "
           "   AND r.status = 'Open') AS reports "
           "FROM properties p JOIN cities c ON p.city_id = c.city_id "
           "JOIN agents a ON p.agent_id = a.agent_id JOIN users u ON a.user_id = u.user_id "
           "WHERE 1 = 1 ")
    args = []
    if search:
        sql += "AND (p.title LIKE %s OR u.full_name LIKE %s OR p.address LIKE %s) "
        like = f"%{search}%"
        args += [like, like, like]
    if city:
        sql += "AND c.city_name = %s "
        args.append(city)
    if status == "hidden":
        sql += "AND p.status = 'hidden' "
    elif status == "reported":
        sql += "AND EXISTS (SELECT 1 FROM reports r WHERE r.property_id = p.property_id AND r.status = 'Open') "
    sql += "ORDER BY reports DESC, p.created_at DESC LIMIT 200"
    rows = _q(sql, args)
    for r in rows:
        r["date"] = r["created_at"].strftime("%d %b %Y") if r["created_at"] else "-"
        price = float(r["price"])
        r["price_text"] = (f"{price/10_000_000:g} Cr" if price >= 10_000_000
                           else f"{price/100_000:g} Lakh" if price >= 100_000 else f"{price:,.0f}")
        if r["purpose"] == "rent":
            r["price_text"] = f"{price:,.0f}/mo"
    return rows


def set_listing_hidden(property_id, hidden):
    return _q("UPDATE properties SET status = %s WHERE property_id = %s",
              ("hidden" if hidden else "available", property_id), commit=True) > 0


def delete_listing(property_id):
    """Delete for good. A listing that already has inquiries is hidden instead."""
    try:
        _q("DELETE FROM properties WHERE property_id = %s", (property_id,), commit=True)
        return "deleted"
    except IntegrityError:
        set_listing_hidden(property_id, True)
        return "hidden"


# ---------------------------------------------------------------- reports
REPORT_REASONS = ["Fake or fraudulent listing", "Wrong price or details", "Photos are not real",
                  "Already sold or rented", "Agent asked for money upfront", "Other"]


def create_report(property_id, user_id, email, reason, details):
    if reason not in REPORT_REASONS:
        return False, "Please choose a reason."
    who_sql, who = ("reporter_user_id = %s", user_id) if user_id else ("reporter_email = %s", email)
    if not who:
        return False, "Please enter your email so we can follow up."
    dup = _q(f"SELECT report_id FROM reports WHERE property_id = %s AND status = 'Open' AND {who_sql}",
             (property_id, who), one=True)
    if dup:
        return False, "You have already reported this listing. Our team is reviewing it."
    _q("INSERT INTO reports (property_id, reporter_user_id, reporter_email, reason, details) "
       "VALUES (%s, %s, %s, %s, %s)",
       (property_id, user_id, None if user_id else email, reason, (details or "")[:500]), commit=True)
    return True, None


def list_reports(status="Open"):
    rows = _q("SELECT r.report_id, r.reason, r.details, r.status, r.created_at, r.reporter_email, "
              "ru.full_name AS reporter_name, p.property_id, p.title, p.status AS prop_status, "
              "c.city_name, au.full_name AS agent, au.user_id AS agent_user, au.is_blocked AS agent_blocked "
              "FROM reports r JOIN properties p ON r.property_id = p.property_id "
              "JOIN cities c ON p.city_id = c.city_id "
              "JOIN agents a ON p.agent_id = a.agent_id JOIN users au ON a.user_id = au.user_id "
              "LEFT JOIN users ru ON r.reporter_user_id = ru.user_id "
              "WHERE r.status = %s ORDER BY r.created_at DESC LIMIT 200", (status,))
    for r in rows:
        r["date"] = r["created_at"].strftime("%d %b %Y, %I:%M %p")
        r["by"] = r["reporter_name"] or r["reporter_email"] or "Guest"
    return rows


def handle_report(report_id, action):
    """action: hide | block | resolve | dismiss"""
    rep = _q("SELECT r.property_id, au.user_id AS agent_user FROM reports r "
             "JOIN properties p ON r.property_id = p.property_id "
             "JOIN agents a ON p.agent_id = a.agent_id JOIN users au ON a.user_id = au.user_id "
             "WHERE r.report_id = %s", (report_id,), one=True)
    if not rep:
        return
    if action in ("hide", "block"):
        set_listing_hidden(rep["property_id"], True)
    if action == "block":
        set_blocked(rep["agent_user"], True, "Blocked after a listing report")
    status = "Dismissed" if action == "dismiss" else "Resolved"
    _q("UPDATE reports SET status = %s WHERE report_id = %s", (status, report_id), commit=True)
    if action in ("hide", "block"):  # close the other open reports of that listing too
        _q("UPDATE reports SET status = 'Resolved' WHERE property_id = %s AND status = 'Open'",
           (rep["property_id"],), commit=True)


# ---------------------------------------------------------------- license check
def _has_real_license(no):
    return bool(no) and not no.startswith(("PENDING-", "DEMO-"))


def get_license(user_id):
    """What the agent sees about their own verification."""
    row = _q("SELECT license_no, license_verified, license_note FROM agents WHERE user_id = %s",
             (user_id,), one=True)
    if not row:
        return None
    if row["license_verified"]:
        state = "verified"
    elif _has_real_license(row["license_no"]):
        state = "review"
    elif row["license_note"]:
        state = "rejected"
    else:
        state = "none"
    return {"state": state, "license_no": row["license_no"], "note": row["license_note"]}


def submit_license(user_id, license_no):
    license_no = (license_no or "").strip().upper()
    if len(license_no) < 5 or len(license_no) > 40:
        return False, "Enter your real license number (5 to 40 characters)."
    if license_no.startswith(("PENDING-", "DEMO-")):
        return False, "Enter your real license number."
    try:
        n = _q("UPDATE agents SET license_no = %s, license_verified = 0, license_note = NULL "
               "WHERE user_id = %s", (license_no, user_id), commit=True)
    except IntegrityError:
        return False, "This license number is already used by another account."
    return (n > 0), None


def list_verification():
    rows = _q("SELECT a.agent_id, a.license_no, u.full_name, u.email, u.phone, u.created_at, "
              "(SELECT COUNT(*) FROM properties p WHERE p.agent_id = a.agent_id) AS listings "
              "FROM agents a JOIN users u ON a.user_id = u.user_id "
              "WHERE a.license_verified = 0 AND a.license_no NOT LIKE 'PENDING-%' "
              "AND a.license_no NOT LIKE 'DEMO-%' ORDER BY u.created_at")
    for r in rows:
        r["joined"] = r["created_at"].strftime("%d %b %Y")
    return rows


def verify_agent(agent_id):
    _q("UPDATE agents SET license_verified = 1, license_note = NULL WHERE agent_id = %s",
       (agent_id,), commit=True)


def reject_agent(agent_id, note):
    _q("UPDATE agents SET license_verified = 0, license_no = CONCAT('PENDING-', agent_id), "
       "license_note = %s WHERE agent_id = %s", ((note or "License could not be verified")[:200], agent_id),
       commit=True)
