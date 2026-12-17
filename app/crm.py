from datetime import datetime
from app.db import get_connection

STATUSES = ["New", "Contacted", "Viewing", "Negotiation", "Closed"]


def update_lead_status(inquiry_id, agent_id, new_status):
    """Change a lead's status, but only if the property belongs to this agent.

    A lead can not be set to "Closed" here. It is closed by recording a deal.
    """
    if new_status not in STATUSES or new_status == "Closed":
        return False

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE inquiries i "
        "JOIN properties p ON i.property_id = p.property_id "
        "SET i.status = %s "
        "WHERE i.inquiry_id = %s AND p.agent_id = %s AND i.status <> 'Closed'",
        (new_status, inquiry_id, agent_id),
    )
    conn.commit()
    cur.close()
    conn.close()
    return True

def add_property(agent_id, title, description, ptype, purpose, price,
                 area, beds, baths, address, city_name):
    """Save a new property for this agent. Returns the new property_id or None."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT city_id FROM cities WHERE city_name = %s", (city_name,))
        row = cur.fetchone()
        if row is None:
            return None

        cur.execute(
            "INSERT INTO properties (title, description, property_type, purpose, "
            "price, area_sqft, bedrooms, bathrooms, address, city_id, agent_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (title, description, ptype, purpose, price, area or None,
             beds, baths, address, row[0], agent_id),
        )
        conn.commit()
        return cur.lastrowid
    except Exception:
        conn.rollback()
        return None
    finally:
        cur.close()
        conn.close()
        
def get_leads(agent_id, status=None):
    """All leads (inquiries) on this agent's properties, newest first.

    Returns (leads, counts). counts has one number per status plus "total".
    """
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    sql = (
        "SELECT i.inquiry_id, i.message, i.status, i.created_at, "
        "p.property_id, p.title AS property, p.purpose, p.price, "
        "p.status AS property_status, ci.city_name AS city, "
        "u.full_name AS client, u.phone, u.email, "
        "(SELECT MIN(v.viewing_date) FROM viewings v "
        " WHERE v.inquiry_id = i.inquiry_id AND v.status = 'Scheduled') AS next_viewing "
        "FROM inquiries i "
        "JOIN properties p ON i.property_id = p.property_id "
        "JOIN cities ci ON p.city_id = ci.city_id "
        "JOIN clients c ON i.client_id = c.client_id "
        "JOIN users u ON c.user_id = u.user_id "
        "WHERE p.agent_id = %s"
    )
    params = [agent_id]
    if status in STATUSES:
        sql += " AND i.status = %s"
        params.append(status)
    sql += " ORDER BY i.created_at DESC, i.inquiry_id DESC"
    cur.execute(sql, tuple(params))
    leads = cur.fetchall()
    for lead in leads:
        lead["date"] = lead["created_at"].strftime("%d %b %Y") if lead["created_at"] else ""
        nv = lead["next_viewing"]
        lead["next_viewing_text"] = nv.strftime("%a, %d %b, %I:%M %p") if nv else ""

    cur.execute(
        "SELECT i.status, COUNT(*) AS n FROM inquiries i "
        "JOIN properties p ON i.property_id = p.property_id "
        "WHERE p.agent_id = %s GROUP BY i.status",
        (agent_id,),
    )
    counts = {row["status"]: row["n"] for row in cur.fetchall()}
    counts["total"] = sum(counts.values())

    cur.close()
    conn.close()
    return leads, counts


# ---------------------------------------------------------------- viewings
VIEWING_STATUSES = ["Scheduled", "Done", "Cancelled"]


def schedule_viewing(inquiry_id, agent_id, when):
    """Book a viewing for one of this agent's leads (or move the booked one).

    Returns True when it worked, False when the lead is not this agent's or is closed.
    """
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            "SELECT i.status, p.status AS property_status FROM inquiries i "
            "JOIN properties p ON i.property_id = p.property_id "
            "WHERE i.inquiry_id = %s AND p.agent_id = %s",
            (inquiry_id, agent_id),
        )
        lead = cur.fetchone()
        if (lead is None or lead["status"] == "Closed"
                or lead["property_status"] != "available"):
            return False

        cur.execute(
            "SELECT viewing_id FROM viewings WHERE inquiry_id = %s AND status = 'Scheduled'",
            (inquiry_id,),
        )
        booked = cur.fetchone()
        if booked:
            cur.execute("UPDATE viewings SET viewing_date = %s WHERE viewing_id = %s",
                        (when, booked["viewing_id"]))
        else:
            cur.execute(
                "INSERT INTO viewings (inquiry_id, viewing_date, status) "
                "VALUES (%s, %s, 'Scheduled')",
                (inquiry_id, when),
            )

        # A new viewing moves a fresh lead to the "Viewing" stage.
        cur.execute(
            "UPDATE inquiries SET status = 'Viewing' "
            "WHERE inquiry_id = %s AND status IN ('New', 'Contacted')",
            (inquiry_id,),
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        cur.close()
        conn.close()


def get_viewings(agent_id, status="Scheduled"):
    """This agent's viewings with one status, plus a count for every status."""
    if status not in VIEWING_STATUSES:
        status = "Scheduled"
    order = "ASC" if status == "Scheduled" else "DESC"

    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT v.viewing_id, v.viewing_date, v.status, "
        "p.property_id, p.title AS property, ci.city_name AS city, "
        "u.full_name AS client, u.phone, u.email "
        "FROM viewings v "
        "JOIN inquiries i ON v.inquiry_id = i.inquiry_id "
        "JOIN properties p ON i.property_id = p.property_id "
        "JOIN cities ci ON p.city_id = ci.city_id "
        "JOIN clients c ON i.client_id = c.client_id "
        "JOIN users u ON c.user_id = u.user_id "
        "WHERE p.agent_id = %s AND v.status = %s "
        "ORDER BY v.viewing_date " + order + ", v.viewing_id " + order,
        (agent_id, status),
    )
    viewings = cur.fetchall()
    now = datetime.now()
    for v in viewings:
        v["when"] = v["viewing_date"].strftime("%a, %d %b %Y, %I:%M %p")
        v["late"] = status == "Scheduled" and v["viewing_date"] < now

    cur.execute(
        "SELECT v.status, COUNT(*) AS n FROM viewings v "
        "JOIN inquiries i ON v.inquiry_id = i.inquiry_id "
        "JOIN properties p ON i.property_id = p.property_id "
        "WHERE p.agent_id = %s GROUP BY v.status",
        (agent_id,),
    )
    counts = {row["status"]: row["n"] for row in cur.fetchall()}

    cur.close()
    conn.close()
    return viewings, counts


def update_viewing_status(viewing_id, agent_id, new_status):
    """Mark one of this agent's booked viewings as Done or Cancelled."""
    if new_status not in ("Done", "Cancelled"):
        return False

    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            "SELECT v.inquiry_id FROM viewings v "
            "JOIN inquiries i ON v.inquiry_id = i.inquiry_id "
            "JOIN properties p ON i.property_id = p.property_id "
            "WHERE v.viewing_id = %s AND p.agent_id = %s AND v.status = 'Scheduled'",
            (viewing_id, agent_id),
        )
        row = cur.fetchone()
        if row is None:
            return False

        cur.execute("UPDATE viewings SET status = %s WHERE viewing_id = %s",
                    (new_status, viewing_id))

        if new_status == "Cancelled":
            # No other booked viewing left: the lead goes back a stage.
            cur.execute(
                "SELECT COUNT(*) AS n FROM viewings "
                "WHERE inquiry_id = %s AND status = 'Scheduled'",
                (row["inquiry_id"],),
            )
            if cur.fetchone()["n"] == 0:
                cur.execute(
                    "UPDATE inquiries SET status = 'Contacted' "
                    "WHERE inquiry_id = %s AND status = 'Viewing'",
                    (row["inquiry_id"],),
                )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        cur.close()
        conn.close()
        
        


# ------------------------------------------------------------------- deals
def close_deal(inquiry_id, agent_id, amount):
    """Close a deal on one of this agent's leads.

    Saves the deal, closes the lead, marks the property sold or rented and
    cancels the viewings that are still booked on that property.
    Returns (True, None) or (False, reason).
    """
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            "SELECT i.status AS lead_status, p.property_id, p.purpose, "
            "p.status AS property_status "
            "FROM inquiries i JOIN properties p ON i.property_id = p.property_id "
            "WHERE i.inquiry_id = %s AND p.agent_id = %s FOR UPDATE",
            (inquiry_id, agent_id),
        )
        row = cur.fetchone()
        if row is None:
            return False, "Lead not found."
        if row["lead_status"] == "Closed":
            return False, "This lead is already closed."
        if row["property_status"] != "available":
            return False, "This property is no longer available."

        cur.execute(
            "INSERT INTO deals (agent_id, inquiry_id, amount) VALUES (%s, %s, %s)",
            (agent_id, inquiry_id, amount),
        )
        cur.execute("UPDATE inquiries SET status = 'Closed' WHERE inquiry_id = %s",
                    (inquiry_id,))
        new_status = "sold" if row["purpose"] == "sale" else "rented"
        cur.execute("UPDATE properties SET status = %s WHERE property_id = %s",
                    (new_status, row["property_id"]))
        # Nobody can view a property that is gone.
        cur.execute(
            "UPDATE viewings v JOIN inquiries i ON v.inquiry_id = i.inquiry_id "
            "SET v.status = 'Cancelled' "
            "WHERE i.property_id = %s AND v.status = 'Scheduled'",
            (row["property_id"],),
        )
        conn.commit()
        return True, None
    except Exception:
        conn.rollback()
        return False, "Could not save the deal. Please try again."
    finally:
        cur.close()
        conn.close()


def get_deals(agent_id, purpose=None):
    """This agent's closed deals (newest first) and a summary of all of them."""
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT d.deal_id, d.amount, d.closed_at, "
        "p.property_id, p.title AS property, p.purpose, ci.city_name AS city, "
        "u.full_name AS client, u.phone, u.email "
        "FROM deals d "
        "JOIN inquiries i ON d.inquiry_id = i.inquiry_id "
        "JOIN properties p ON i.property_id = p.property_id "
        "JOIN cities ci ON p.city_id = ci.city_id "
        "JOIN clients c ON i.client_id = c.client_id "
        "JOIN users u ON c.user_id = u.user_id "
        "WHERE d.agent_id = %s ORDER BY d.closed_at DESC, d.deal_id DESC",
        (agent_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()

    summary = {"count": len(rows), "sold": 0, "rented": 0, "sale_value": 0}
    for d in rows:
        d["amount_text"] = f"PKR {float(d['amount']):,.0f}"
        d["date"] = d["closed_at"].strftime("%d %b %Y") if d["closed_at"] else ""
        if d["purpose"] == "sale":
            summary["sold"] += 1
            summary["sale_value"] += float(d["amount"])
        else:
            summary["rented"] += 1
    summary["sale_value_text"] = f"PKR {summary['sale_value']:,.0f}"

    if purpose in ("sale", "rent"):
        rows = [d for d in rows if d["purpose"] == purpose]
    return rows, summary


def get_client_deals(client_id):
    """Deals that were closed on this client's inquiries (newest first)."""
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT d.amount, d.closed_at, p.property_id, p.title AS property, "
        "p.purpose, ci.city_name AS city, au.full_name AS agent "
        "FROM deals d "
        "JOIN inquiries i ON d.inquiry_id = i.inquiry_id "
        "JOIN properties p ON i.property_id = p.property_id "
        "JOIN cities ci ON p.city_id = ci.city_id "
        "JOIN agents a ON d.agent_id = a.agent_id "
        "JOIN users au ON a.user_id = au.user_id "
        "WHERE i.client_id = %s ORDER BY d.closed_at DESC, d.deal_id DESC",
        (client_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    for d in rows:
        d["amount_text"] = f"PKR {float(d['amount']):,.0f}"
        d["date"] = d["closed_at"].strftime("%d %b %Y") if d["closed_at"] else ""
    return rows