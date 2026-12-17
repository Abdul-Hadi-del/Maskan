from app.db import get_connection

BASE_SQL = """
    SELECT p.property_id, p.title, p.description, p.property_type, p.purpose, p.price,
           p.area_sqft, p.bedrooms, p.bathrooms, p.address, p.agent_id, p.created_at, p.status,
           c.city_name, au.is_blocked AS agent_blocked
    FROM properties p
    JOIN cities c ON p.city_id = c.city_id
    JOIN agents ag ON p.agent_id = ag.agent_id
    JOIN users au ON ag.user_id = au.user_id
"""


def _price_text(price, purpose):
    price = float(price)
    if purpose == "rent":
        return f"{price:,.0f} / month"
    if price >= 10_000_000:
        return f"{price / 10_000_000:g} Crore"
    if price >= 100_000:
        return f"{price / 100_000:g} Lakh"
    return f"{price:,.0f}"


def _shape(row):
    """Convert a database row into the dictionary the templates expect."""
    address = row["address"]
    city = row["city_name"]
    location = address if city.lower() in address.lower() else f"{address}, {city}"
    area = f"{float(row['area_sqft']):,.0f} sq ft" if row["area_sqft"] else "-"

    return {
        "id": row["property_id"],
        "title": row["title"],
        "description": row["description"],
        "location": location,
        "city": city,
        "type": row["property_type"],
        "kind": row["purpose"],
        "purpose": "For sale" if row["purpose"] == "sale" else "For rent",
        "price": _price_text(row["price"], row["purpose"]),
        "price_num": float(row["price"]),
        "beds": row["bedrooms"],
        "baths": row["bathrooms"],
        "area": area,
        "agent_id": row["agent_id"],
        "status": row["status"],
        "created_at": row.get("created_at"),
    }


def get_properties():
    """All available properties, newest first."""
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(BASE_SQL + " WHERE p.status = 'available' AND au.is_blocked = 0 "
                           "ORDER BY p.created_at DESC, p.property_id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [_shape(r) for r in rows]


def get_property(property_id):
    """One property by id, or None if it does not exist."""
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(BASE_SQL + " WHERE p.property_id = %s", (property_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if row is None or row["agent_blocked"] or row["status"] == "hidden":
        return None  # listings of a blocked agent are hidden
    return _shape(row)


def get_agent(agent_id):
    """Agent name, phone, email and number of closed deals."""
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT u.full_name AS name, u.phone, u.email, a.license_verified AS verified, "
        "(SELECT COUNT(*) FROM deals d WHERE d.agent_id = a.agent_id) AS deals "
        "FROM agents a JOIN users u ON a.user_id = u.user_id "
        "WHERE a.agent_id = %s",
        (agent_id,),
    )
    agent = cur.fetchone()
    cur.close()
    conn.close()
    return agent