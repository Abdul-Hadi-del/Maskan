"""Password reset, email verification and the agent's own property tools."""
import hashlib
import secrets

from mysql.connector import IntegrityError
from werkzeug.security import generate_password_hash

from app.admin import _q


def _hash(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def accounts_by_email(email):
    return _q("SELECT user_id, full_name, role FROM users WHERE email = %s AND role <> 'admin'",
              (email,))


def make_token(user_id, purpose, hours):
    raw = secrets.token_urlsafe(32)
    _q("INSERT INTO email_tokens (token_hash, user_id, purpose, expires_at) "
       "VALUES (%s, %s, %s, NOW() + INTERVAL %s HOUR)", (_hash(raw), user_id, purpose, hours), commit=True)
    return raw


def peek_token(raw, purpose):
    row = _q("SELECT user_id FROM email_tokens WHERE token_hash = %s AND purpose = %s "
             "AND used = 0 AND expires_at > NOW()", (_hash(raw), purpose), one=True)
    return row["user_id"] if row else None


def use_token(raw, purpose):
    uid = peek_token(raw, purpose)
    if uid:
        _q("UPDATE email_tokens SET used = 1 WHERE token_hash = %s", (_hash(raw),), commit=True)
    return uid


def set_password(user_id, password):
    _q("UPDATE users SET password_hash = %s WHERE user_id = %s",
       (generate_password_hash(password), user_id), commit=True)


def mark_verified(user_id):
    _q("UPDATE users SET email_verified = 1 WHERE user_id = %s", (user_id,), commit=True)


def get_email(user_id):
    row = _q("SELECT email, full_name FROM users WHERE user_id = %s", (user_id,), one=True)
    return row


# ------------------------------------------------------------ agent's properties
def my_properties(agent_id):
    rows = _q("SELECT p.property_id, p.title, p.property_type, p.purpose, p.price, p.status, "
              "p.created_at, c.city_name, "
              "(SELECT COUNT(*) FROM inquiries i WHERE i.property_id = p.property_id) AS inquiries "
              "FROM properties p JOIN cities c ON p.city_id = c.city_id "
              "WHERE p.agent_id = %s ORDER BY p.created_at DESC", (agent_id,))
    for r in rows:
        price = float(r["price"])
        r["price_text"] = (f"{price:,.0f} / month" if r["purpose"] == "rent"
                           else f"{price/10_000_000:g} Crore" if price >= 10_000_000
                           else f"{price/100_000:g} Lakh" if price >= 100_000 else f"{price:,.0f}")
        r["date"] = r["created_at"].strftime("%d %b %Y")
    return rows


def get_own_property(property_id, agent_id):
    return _q("SELECT p.property_id, p.title, p.description, p.property_type AS type, "
              "p.purpose, p.price, p.area_sqft AS area, p.bedrooms AS beds, p.bathrooms AS baths, "
              "p.address, p.status, c.city_name AS city "
              "FROM properties p JOIN cities c ON p.city_id = c.city_id "
              "WHERE p.property_id = %s AND p.agent_id = %s", (property_id, agent_id), one=True)


def update_property(property_id, agent_id, title, description, ptype, purpose, price,
                    area, beds, baths, address, city):
    city_row = _q("SELECT city_id FROM cities WHERE city_name = %s", (city,), one=True)
    if not city_row:
        return False
    return _q("UPDATE properties SET title=%s, description=%s, property_type=%s, purpose=%s, "
              "price=%s, area_sqft=%s, bedrooms=%s, bathrooms=%s, address=%s, city_id=%s "
              "WHERE property_id=%s AND agent_id=%s AND status <> 'hidden'",
              (title, description, ptype, purpose, price, area or None, beds, baths, address,
               city_row["city_id"], property_id, agent_id), commit=True) >= 0


def set_own_status(property_id, agent_id, status):
    """available / sold / rented. A listing hidden by admin can not be changed."""
    return _q("UPDATE properties SET status = %s WHERE property_id = %s AND agent_id = %s "
              "AND status <> 'hidden'", (status, property_id, agent_id), commit=True) > 0


def delete_own_property(property_id, agent_id):
    """Returns 'deleted', 'has_inquiries' or 'missing'."""
    try:
        n = _q("DELETE FROM properties WHERE property_id = %s AND agent_id = %s",
               (property_id, agent_id), commit=True)
        return "deleted" if n else "missing"
    except IntegrityError:
        return "has_inquiries"
