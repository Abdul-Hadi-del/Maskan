"""CSRF protection, login rate limit and safe response headers."""
import hmac
import re
import secrets
import time

from flask import abort, request, session

# ---- CSRF: every POST must carry the token that belongs to the session
_FORM = re.compile(r'(<form\b[^>]*\bmethod\s*=\s*["\']?post["\']?[^>]*>)', re.I)


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def check_csrf():
    if request.method in ("GET", "HEAD", "OPTIONS") or request.endpoint == "static":
        return
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
    if not hmac.compare_digest(sent, session.get("csrf", "")):
        abort(400, "Security check failed. Please go back, refresh the page and try again.")


def add_headers(resp):
    """Adds the hidden token to every POST form and safe headers to every response."""
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if resp.mimetype == "text/html" and not resp.direct_passthrough:
        html = resp.get_data(as_text=True)
        field = f'<input type="hidden" name="csrf_token" value="{csrf_token()}">'
        resp.set_data(_FORM.sub(lambda m: m.group(1) + field, html))
    return resp


# ---- login rate limit (kept in memory, resets when the server restarts)
_FAILS = {}
MAX_TRIES, WINDOW = 5, 10 * 60


def _key(email):
    return f"{request.remote_addr}|{(email or '').lower()}"


def locked_for(email):
    """Seconds left if this person/email is locked, else 0."""
    now = time.time()
    tries = [t for t in _FAILS.get(_key(email), []) if now - t < WINDOW]
    _FAILS[_key(email)] = tries
    return int(WINDOW - (now - tries[0])) if len(tries) >= MAX_TRIES else 0


def note_fail(email):
    _FAILS.setdefault(_key(email), []).append(time.time())


def note_ok(email):
    _FAILS.pop(_key(email), None)


def lock_message(seconds):
    return f"Too many wrong attempts. Please wait {max(1, seconds // 60 + 1)} minutes and try again."
