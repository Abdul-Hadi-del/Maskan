"""Adds demo listings: 25 for sale + 25 for rent in each of the 4 cities.

Run once from the project folder:
    venv\Scripts\python.exe seed.py
It creates a demo agent (demo.agent@maskan.pk / Demo@12345) that owns them.
Run it with --force to add them again.
"""
import random
import sys
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from app.db import get_connection

AREAS = {
    "Karachi": ["DHA Phase 6", "DHA Phase 8", "Clifton Block 5", "Gulshan-e-Iqbal", "Bahria Town Karachi",
                "North Nazimabad", "PECHS", "Gulistan-e-Jauhar", "Scheme 33", "Saddar"],
    "Lahore": ["DHA Phase 5", "Gulberg III", "Johar Town", "Bahria Town Lahore", "Model Town",
               "Wapda Town", "Cantt", "Faisal Town", "Valencia Town", "Askari 10"],
    "Islamabad": ["F-7", "F-10", "E-11", "G-13", "DHA Phase 2", "Bahria Enclave",
                  "Gulberg Greens", "I-8", "D-12", "B-17"],
    "Rawalpindi": ["Bahria Town Phase 8", "Satellite Town", "Chaklala Scheme 3", "Saddar", "DHA Phase 1",
                   "Westridge", "Gulraiz", "Adiala Road", "Peshawar Road", "Lalazar"],
}
# price ranges (PKR): sale in crore-ish, rent per month
SALE = {"House": (25_000_000, 150_000_000), "Flat": (6_000_000, 45_000_000), "Plot": (4_000_000, 80_000_000)}
RENT = {"House": (80_000, 450_000), "Flat": (35_000, 200_000)}
ADJ = ["Modern", "Spacious", "Elegant", "Brand new", "Luxury", "Corner", "Well-kept", "Family-friendly"]
DESC = ("Well located and close to schools, markets and main roads. "
        "Contact the agent to arrange a viewing.")


def main(force=False):
    rnd = random.Random(2026)
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    cur.execute("SELECT user_id FROM users WHERE email = 'demo.agent@maskan.pk'")
    row = cur.fetchone()
    if row:
        cur.execute("SELECT agent_id FROM agents WHERE user_id = %s", (row["user_id"],))
        agent_id = cur.fetchone()["agent_id"]
        cur.execute("SELECT COUNT(*) AS n FROM properties WHERE agent_id = %s", (agent_id,))
        if cur.fetchone()["n"] >= 50 and not force:
            print("Demo listings already exist. Use --force to add them again.")
            return
    else:
        cur.execute(
            "INSERT INTO users (full_name, email, password_hash, phone, role) VALUES (%s,%s,%s,%s,'agent')",
            ("Maskan Demo Agent", "demo.agent@maskan.pk", generate_password_hash("Demo@12345"), "0300-0000000"))
        uid = cur.lastrowid
        cur.execute("INSERT INTO agents (user_id, license_no) VALUES (%s, %s)", (uid, f"DEMO-{uid}"))
        agent_id = cur.lastrowid

    cur.execute("SELECT city_id, city_name FROM cities")
    city_ids = {r["city_name"]: r["city_id"] for r in cur.fetchall()}

    now = datetime.now()
    added = 0
    for city, areas in AREAS.items():
        for purpose in ("sale", "rent"):
            for i in range(25):
                ptype = rnd.choice(["House", "Flat", "Plot"] if purpose == "sale" else ["House", "Flat"])
                lo, hi = (SALE if purpose == "sale" else RENT)[ptype]
                price = round(rnd.uniform(lo, hi), -4 if purpose == "sale" else -3)
                if ptype == "Plot":
                    beds = baths = 0
                    area = rnd.choice([1125, 1800, 2250, 4500, 9000])
                elif ptype == "Flat":
                    beds = rnd.choice([1, 2, 2, 3, 3, 4]); baths = max(1, beds - rnd.choice([0, 1]))
                    area = 450 + beds * 380 + rnd.randint(0, 150)
                else:
                    beds = rnd.choice([3, 4, 4, 5, 6]); baths = beds - rnd.choice([0, 1])
                    area = 1500 + beds * 700 + rnd.randint(0, 500)
                area_name = rnd.choice(areas)
                if ptype == "Plot":
                    title = f"{area} sq ft residential plot in {area_name}"
                else:
                    title = f"{rnd.choice(ADJ)} {beds} bed {ptype.lower()} in {area_name}"
                # the first 3 of each city are very recent, so the home ticker has real data
                if purpose == "sale" and i < 3:
                    created = now - timedelta(minutes=rnd.randint(1, 55))
                else:
                    created = now - timedelta(days=rnd.randint(1, 60), hours=rnd.randint(0, 23))
                cur.execute(
                    "INSERT INTO properties (title, description, property_type, purpose, price, area_sqft, "
                    "bedrooms, bathrooms, address, city_id, agent_id, status, created_at) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'available',%s)",
                    (title, DESC, ptype, purpose, price, area, beds, baths,
                     f"{area_name}, {city}", city_ids[city], agent_id, created))
                added += 1
    conn.commit()
    cur.close()
    conn.close()
    print(f"Done. Added {added} properties (25 sale + 25 rent per city).")


if __name__ == "__main__":
    main("--force" in sys.argv)
