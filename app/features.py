"""Photos, saved homes and real numbers for the home page."""
import os
import secrets

from app.admin import _q

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "static", "uploads", "properties")
MAX_PHOTOS = 6
MAX_BYTES = 4 * 1024 * 1024


def _kind(head):
    """Real file type from the first bytes (not from the file name)."""
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return None


def photos_for(property_id):
    rows = _q("SELECT photo_id, filename FROM property_photos WHERE property_id = %s ORDER BY photo_id",
              (property_id,))
    return [{"id": r["photo_id"], "url": "/static/uploads/" + r["filename"]} for r in rows]


def cover_url(property_id):
    row = _q("SELECT filename FROM property_photos WHERE property_id = %s ORDER BY photo_id LIMIT 1",
             (property_id,), one=True)
    return "/static/uploads/" + row["filename"] if row else None


def save_photos(property_id, files):
    """Saves valid jpg/png/webp files. Returns (saved, skipped)."""
    have = len(photos_for(property_id))
    saved = skipped = 0
    folder = os.path.join(UPLOAD_DIR, str(property_id))
    for f in files:
        if not f or not f.filename:
            continue
        data = f.read(MAX_BYTES + 1)
        ext = _kind(data[:12])
        if have + saved >= MAX_PHOTOS or ext is None or len(data) > MAX_BYTES:
            skipped += 1
            continue
        os.makedirs(folder, exist_ok=True)
        name = secrets.token_hex(8) + ext
        with open(os.path.join(folder, name), "wb") as out:
            out.write(data)
        _q("INSERT INTO property_photos (property_id, filename) VALUES (%s, %s)",
           (property_id, f"properties/{property_id}/{name}"), commit=True)
        saved += 1
    return saved, skipped


def delete_photos(property_id, photo_ids):
    for pid in photo_ids:
        row = _q("SELECT filename FROM property_photos WHERE photo_id = %s AND property_id = %s",
                 (pid, property_id), one=True)
        if row:
            _q("DELETE FROM property_photos WHERE photo_id = %s", (pid,), commit=True)
            try:
                os.remove(os.path.join(os.path.dirname(UPLOAD_DIR), row["filename"]))
            except OSError:
                pass


# ---- saved homes
def saved_ids(user_id):
    return {r["property_id"] for r in _q("SELECT property_id FROM favorites WHERE user_id = %s", (user_id,))}


def toggle_saved(user_id, property_id):
    """Returns True if the home is saved now, False if it was removed."""
    n = _q("DELETE FROM favorites WHERE user_id = %s AND property_id = %s", (user_id, property_id), commit=True)
    if n:
        return False
    _q("INSERT IGNORE INTO favorites (user_id, property_id) VALUES (%s, %s)", (user_id, property_id), commit=True)
    return True


# ---- real numbers for the home page
def site_stats():
    return _q(
        "SELECT "
        "(SELECT COUNT(*) FROM properties p JOIN agents a ON p.agent_id = a.agent_id "
        "  JOIN users u ON a.user_id = u.user_id WHERE p.status = 'available' AND u.is_blocked = 0) AS properties, "
        "(SELECT COUNT(*) FROM users WHERE role = 'agent' AND is_blocked = 0) AS agents, "
        "(SELECT COUNT(*) FROM users WHERE role = 'client' AND is_blocked = 0) AS clients, "
        "(SELECT COUNT(*) FROM deals) AS deals", one=True)
