import os
from datetime import datetime

from flask import (Blueprint, g, jsonify, Response, abort, redirect, render_template, request,
                   session, url_for)

from app.auth import check_login, create_user, get_agent_id, save_inquiry
from app.crm import (STATUSES, VIEWING_STATUSES, add_property, close_deal,
                     get_client_deals, get_deals, get_leads, get_viewings,
                     schedule_viewing, update_lead_status,
                     update_viewing_status)
from app import accounts as acc
from app import admin as adm
from app.mailer import send_mail
from app.admin import (REPORT_REASONS, get_account_state, get_license, get_stats,
                       list_users, set_blocked)
from app.db import get_connection
from app.images import make_svg
from app import features as feat
from app import security as sec
from app.queries import get_properties, get_property, get_agent

main = Blueprint("main", __name__)

CITIES = ["Karachi", "Lahore", "Islamabad", "Rawalpindi"]


CITY_INFO = {
    "Karachi": "City of lights, by the sea",
    "Lahore": "The heart of Punjab",
    "Islamabad": "Green capital below the Margallas",
    "Rawalpindi": "The busy twin city",
}


def _current_city():
    """The city the visitor picked: login session first, then the cookie."""
    city = session.get("city") or request.cookies.get("maskan_city")
    return city if city in CITIES else None


@main.app_context_processor
def inject_city():
    return {"current_city": _current_city(), "all_cities": CITIES,
            "city_info": CITY_INFO}


@main.before_request
def block_check():
    """A blocked or deleted account is logged out on its very next click."""
    if request.endpoint in (None, "static") or not session.get("user_id"):
        return None
    state = get_account_state(session["user_id"])
    if state is None or state["is_blocked"]:
        reason = state["blocked_reason"] if state else None
        session.clear()
        flash_msg = "blocked" if state else "gone"
        resp = redirect(url_for("main.login", notice=flash_msg))
        resp.delete_cookie("maskan_city")
        return resp
    g.email_verified = bool(state["email_verified"]) or state["role"] == "admin"
    return None


@main.app_context_processor
def inject_verify():
    return {"email_unverified": session.get("user_id") and not getattr(g, "email_verified", True)}


def _admin_only():
    return session.get("role") != "admin"


def _log(action, target=None, detail=None):
    adm.log_action(session.get("user_id"), session.get("name", "admin"), action, target, detail)


@main.route("/admin/log")
def admin_log():
    if _admin_only():
        return redirect(url_for("main.admin_login"))
    q = request.args.get("q", "").strip()
    return render_template("admin_log.html", stats=get_stats(), adm_page="log", role="", q=q,
                           items=adm.list_log(q))


@main.app_context_processor
def inject_license():
    def license_state():
        if session.get("role") == "agent" and session.get("user_id"):
            return get_license(session["user_id"])
        return None
    return {"license_state": license_state, "report_reasons": REPORT_REASONS}


@main.record_once
def set_secret_key(state):
    """Flask needs a secret key to keep the login session safe."""
    key = os.getenv("SECRET_KEY", "")
    if not key or key == "maskan-dev-secret-change-me":
        import secrets
        key = secrets.token_hex(32)
        print("WARNING: SECRET_KEY is not set in .env. Using a temporary key "
              "(everybody gets logged out whenever the server restarts).")
    state.app.secret_key = key
    state.app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    state.app.config["SESSION_COOKIE_HTTPONLY"] = True
    state.app.config["SESSION_COOKIE_SECURE"] = os.getenv("MASKAN_HTTPS") == "1"
    state.app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024


@main.app_context_processor
def inject_csrf():
    return {"csrf_token": sec.csrf_token}


@main.before_request
def csrf_guard():
    sec.check_csrf()


@main.after_request
def safe_headers(resp):
    return sec.add_headers(resp)


@main.app_errorhandler(413)
def too_big(_e):
    return "Photos are too big. Keep each under 4 MB.", 413


@main.app_context_processor
def inject_saved():
    def is_fav(pid):
        if session.get("role") != "client" or not session.get("user_id"):
            return False
        if "saved" not in g:
            try:
                g.saved = feat.saved_ids(session["user_id"])
            except Exception:
                g.saved = set()
        return pid in g.saved
    return {"is_fav": is_fav}


def _ago(when):
    secs = max(0, int((datetime.now() - when).total_seconds()))
    if secs < 60:
        return "just now"
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if secs >= size:
            n = secs // size
            return f"{n} {unit}{'s' if n != 1 else ''} ago"


@main.route("/")
def home():
    all_props = get_properties()
    # Live ticker: only real listings, newest first, with their real time.
    ticker = []
    for p in sorted([p for p in all_props if p.get("created_at")],
                    key=lambda p: p["created_at"], reverse=True)[:5]:
        bed = f"{p['beds']} bed " if p["beds"] else ""
        ticker.append({
            "text": f"{bed}{p['type'].lower()} in {p['location']}",
            "when": _ago(p["created_at"]),
            "url": url_for("main.property_detail", property_id=p["id"]),
        })
    featured = {"all": all_props[:3]}
    for c in CITIES:
        featured[c.lower()] = [p for p in all_props if p["city"] == c][:3]
    try:
        stats = feat.site_stats()
    except Exception:
        stats = None
    return render_template("index.html", featured=featured, ticker=ticker, stats=stats)


@main.route("/property-image/<int:property_id>.svg")
def property_image(property_id):
    prop = get_property(property_id)
    if prop is None:
        abort(404)
    try:
        cover = feat.cover_url(property_id)
    except Exception:
        cover = None
    if cover:  # a real photo exists: use it instead of the drawing
        resp = redirect(cover)
        resp.headers["Cache-Control"] = "no-cache"
        return resp
    resp = Response(make_svg(property_id, prop["type"], prop["kind"]),
                    mimetype="image/svg+xml")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@main.route("/properties")
def properties():
    purpose = request.args.get("purpose", "")
    city = request.args.get("city")
    if city is None:
        city = _current_city() or ""
    elif city == "all":
        city = ""
    ptype = request.args.get("type", "")
    beds = request.args.get("beds", type=int)
    max_price = request.args.get("price", type=int)

    results = get_properties()

    if purpose:
        results = [p for p in results if p["kind"] == purpose]
    if city:
        results = [p for p in results if p["city"] == city]
    if ptype:
        results = [p for p in results if p["type"] == ptype]
    if beds:
        results = [p for p in results if p["beds"] >= beds]
    if max_price:
        results = [p for p in results if p["price_num"] <= max_price]

    total = len(results)
    per = 12
    pages = max(1, -(-total // per))
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    start = (page - 1) * per
    results = results[start:start + per]
    keep = {k: v for k, v in (("purpose", purpose), ("city", city or "all"), ("type", ptype),
                              ("beds", beds), ("price", max_price)) if v}
    pager = {"page": page, "pages": pages, "total": total, "from": start + 1 if total else 0,
             "to": start + len(results), "keep": keep,
             "window": [n for n in range(1, pages + 1) if abs(n - page) <= 2 or n in (1, pages)]}

    filters = {
        "purpose": purpose,
        "city": city,
        "type": ptype,
        "beds": beds,
        "price": max_price or "",
    }

    return render_template("properties.html", properties=results, f=filters, pager=pager)


@main.route("/property/<int:property_id>", methods=["GET", "POST"])
def property_detail(property_id):
    prop = get_property(property_id)
    if prop is None:
        abort(404)

    agent = get_agent(prop["agent_id"])

    error = None
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        message = request.form.get("message", "").strip()

        logged_in_client = session.get("user_id") if session.get("role") == "client" else None
        if prop["status"] != "available":
            saved, error = False, "This property is no longer available."
        else:
            saved, error = save_inquiry(property_id, name, email, phone, message,
                                        logged_in_client)
        if saved:
            # Redirect so that refreshing the page does not send the form again.
            return redirect(url_for("main.property_detail",
                                    property_id=property_id, sent=1))

    sent = request.args.get("sent") == "1"

    similar = [
        p for p in get_properties()
        if p["city"] == prop["city"] and p["id"] != prop["id"]
    ][:3]

    try:
        photos = feat.photos_for(property_id)
    except Exception:
        photos = []
    return render_template("property.html", prop=prop, agent=agent,
                           sent=sent, error=error, similar=similar, photos=photos)


@main.route("/cities")
def cities():
    all_properties = get_properties()
    city_list = [
        {"name": c, "count": len([p for p in all_properties if p["city"] == c])}
        for c in CITIES
    ]
    return render_template("cities.html", cities=city_list)


@main.route("/how-it-works")
def how_it_works():
    return render_template("how_it_works.html")


def _send_verification(user_id, email, name):
    token = acc.make_token(user_id, "verify", 72)
    link = url_for("main.verify_email", token=token, _external=True)
    send_mail(email, "Verify your Maskan email",
              f"Hi {name},\n\nPlease confirm your email by opening this link (valid for 3 days):\n{link}\n\n"
              "If you did not create a Maskan account, ignore this email.")


@main.route("/verify-email/<token>")
def verify_email(token):
    uid = acc.use_token(token, "verify")
    if uid:
        acc.mark_verified(uid)
        return render_template("message.html", title="Email verified",
                               text="Thank you. Your email is now verified.", ok=True)
    return render_template("message.html", title="Link not valid",
                           text="This link has expired or was already used. Log in and ask for a new one.", ok=False)


@main.route("/resend-verification", methods=["POST"])
def resend_verification():
    if session.get("user_id"):
        me = acc.get_email(session["user_id"])
        if me:
            _send_verification(session["user_id"], me["email"], me["full_name"])
    return redirect(request.referrer or url_for("main.home"))


@main.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    sent = False
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        sec.note_fail(email)  # each request counts, so nobody can spam reset emails
        accounts = acc.accounts_by_email(email) if email and not sec.locked_for(email) else []
        if accounts:
            lines = []
            for a in accounts:
                token = acc.make_token(a["user_id"], "reset", 1)
                lines.append(f"{a['role'].capitalize()} account: "
                             + url_for("main.reset_password", token=token, _external=True))
            send_mail(email, "Reset your Maskan password",
                      "We got a request to reset your password. Open the link for your account "
                      "(valid for 1 hour):\n\n" + "\n".join(lines) +
                      "\n\nIf you did not ask for this, ignore this email.")
        sent = True  # same answer whether or not the email exists
    return render_template("forgot.html", sent=sent)


@main.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    if acc.peek_token(token, "reset") is None:
        return render_template("message.html", title="Link not valid",
                               text="This reset link has expired or was already used. Ask for a new one.", ok=False,
                               link=url_for("main.forgot_password"), link_text="Forgot password")
    error = None
    if request.method == "POST":
        pw, pw2 = request.form.get("password", ""), request.form.get("password2", "")
        if len(pw) < 8:
            error = "Password must be at least 8 characters."
        elif pw != pw2:
            error = "The two passwords do not match."
        else:
            uid = acc.use_token(token, "reset")
            acc.set_password(uid, pw)
            return render_template("message.html", title="Password changed",
                                   text="Your password was changed. You can log in now.", ok=True,
                                   link=url_for("main.login"), link_text="Log in")
    return render_template("reset.html", error=error)


@main.route("/register", methods=["GET", "POST"])
def register():
    error = None
    success = False

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "client")

        if role not in ("client", "agent"):
            role = "client"

        if len(password) < 8:
            error = "Password must be at least 8 characters."
        else:
            success, error = create_user(name, email, phone, password, role)
            if success:
                for a in acc.accounts_by_email(email):
                    if a["role"] == role:
                        _send_verification(a["user_id"], email, a["full_name"])

    return render_template("register.html", error=error, success=success)


@main.route("/login", methods=["GET", "POST"])
def login():
    error = None
    role = request.values.get("role", "client")
    if role not in ("client", "agent"):
        role = "client"

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        wait = sec.locked_for(email)
        user = None if wait else check_login(email, password, role)

        if wait:
            error = sec.lock_message(wait)
        elif user is None:
            sec.note_fail(email)
            error = "Wrong email or password for this account type."
        elif user["is_blocked"]:
            error = ("This account has been blocked by Maskan admin"
                     + (f": {user['blocked_reason']}" if user["blocked_reason"] else ".")
                     + " Contact support if you think this is a mistake.")
        else:
            sec.note_ok(email)
            session.clear()
            session["user_id"] = user["user_id"]
            session["name"] = user["full_name"]
            session["role"] = user["role"]
            # After login the user picks a city; it themes their whole view.
            return redirect(url_for("main.choose_city", welcome=1))

    if request.method == "GET" and request.args.get("notice") == "blocked":
        error = "Your account has been blocked by Maskan admin. Contact support if this is a mistake."
    return render_template("login.html", error=error, role=role)


@main.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        wait = sec.locked_for(email)
        user = None if wait else check_login(email, request.form.get("password", ""), "admin")
        if wait:
            error = sec.lock_message(wait)
        elif user is None:
            sec.note_fail(email)
            error = "Wrong email or password."
        else:
            sec.note_ok(email)
            session.clear()
            session["user_id"] = user["user_id"]
            session["name"] = user["full_name"]
            session["role"] = "admin"
            return redirect(url_for("main.admin_panel"))
    return render_template("login.html", error=error, role="admin")


@main.route("/admin")
def admin_panel():
    if _admin_only():
        return redirect(url_for("main.admin_login"))
    role = request.args.get("role", "")
    search = request.args.get("q", "").strip()
    return render_template("admin.html", stats=get_stats(), adm_page="users",
                           users=list_users(role, search), role=role, q=search,
                           done=request.args.get("done"))


@main.route("/admin/listings")
def admin_listings():
    if _admin_only():
        return redirect(url_for("main.admin_login"))
    q = request.args.get("q", "").strip()
    city = request.args.get("city", "")
    status = request.args.get("status", "")
    return render_template("admin_listings.html", stats=get_stats(), adm_page="listings",
                           role="", q=q, city=city, status=status,
                           items=adm.list_listings(q, city if city in CITIES else "", status),
                           done=request.args.get("done"))


@main.route("/admin/listing/<int:property_id>/<action>", methods=["POST"])
def admin_listing_action(property_id, action):
    if _admin_only():
        abort(403)
    done = action
    label = adm.property_label(property_id)
    _log({"hide": "Hid listing", "unhide": "Unhid listing", "delete": "Deleted listing"}.get(action, action), label)
    if action == "hide":
        adm.set_listing_hidden(property_id, True)
    elif action == "unhide":
        adm.set_listing_hidden(property_id, False)
    elif action == "delete":
        done = adm.delete_listing(property_id)
    else:
        abort(400)
    return redirect(url_for("main.admin_listings", done=done, q=request.form.get("back_q", ""),
                            city=request.form.get("back_city", ""), status=request.form.get("back_status", "")))


@main.route("/admin/reports")
def admin_reports():
    if _admin_only():
        return redirect(url_for("main.admin_login"))
    status = request.args.get("status", "Open")
    if status not in ("Open", "Resolved", "Dismissed"):
        status = "Open"
    return render_template("admin_reports.html", stats=get_stats(), adm_page="reports",
                           role="", q="", status=status, items=adm.list_reports(status),
                           done=request.args.get("done"))


@main.route("/admin/report/<int:report_id>/<action>", methods=["POST"])
def admin_report_action(report_id, action):
    if _admin_only():
        abort(403)
    if action not in ("hide", "block", "resolve", "dismiss"):
        abort(400)
    title, reason = adm.report_label(report_id)
    adm.handle_report(report_id, action)
    _log({"hide": "Report: hid listing", "block": "Report: hid listing and blocked agent",
          "resolve": "Report: resolved", "dismiss": "Report: dismissed"}[action], title, reason)
    return redirect(url_for("main.admin_reports", done=action))


@main.route("/admin/verification")
def admin_verification():
    if _admin_only():
        return redirect(url_for("main.admin_login"))
    return render_template("admin_verify.html", stats=get_stats(), adm_page="verify",
                           role="", q="", items=adm.list_verification(),
                           done=request.args.get("done"))


@main.route("/admin/agent/<int:agent_id>/<action>", methods=["POST"])
def admin_agent_license(agent_id, action):
    if _admin_only():
        abort(403)
    label = adm.agent_label(agent_id)
    if action == "verify":
        adm.verify_agent(agent_id)
        _log("Verified license", label)
    elif action == "reject":
        note = request.form.get("note", "").strip()
        adm.reject_agent(agent_id, note)
        _log("Rejected license", label, note or None)
    else:
        abort(400)
    return redirect(url_for("main.admin_verification", done=action))


@main.route("/property/<int:property_id>/report", methods=["POST"])
def report_property(property_id):
    if get_property(property_id) is None:
        abort(404)
    uid = session.get("user_id")
    ok, error = adm.create_report(
        property_id, uid, request.form.get("email", "").strip().lower(),
        request.form.get("reason", ""), request.form.get("details", "").strip())
    return redirect(url_for("main.property_detail", property_id=property_id,
                            reported="1" if ok else "0", rmsg=error or ""))


@main.route("/dashboard/license", methods=["POST"])
def submit_license_route():
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))
    ok, error = adm.submit_license(session["user_id"], request.form.get("license_no", ""))
    return redirect(url_for("main.dashboard", lic="ok" if ok else "bad", lmsg=error or ""))


@main.route("/admin/user/<int:user_id>/block", methods=["POST"])
def admin_block(user_id):
    if _admin_only():
        abort(403)
    if user_id == session.get("user_id"):
        abort(400)
    reason = request.form.get("reason", "").strip()[:240] or "Suspected fraud"
    label = adm.user_label(user_id)
    set_blocked(user_id, True, reason)
    _log("Blocked user", label, reason)
    return redirect(url_for("main.admin_panel", done="blocked",
                            role=request.form.get("back_role", ""), q=request.form.get("back_q", "")))


@main.route("/admin/user/<int:user_id>/unblock", methods=["POST"])
def admin_unblock(user_id):
    if _admin_only():
        abort(403)
    label = adm.user_label(user_id)
    set_blocked(user_id, False)
    _log("Unblocked user", label)
    return redirect(url_for("main.admin_panel", done="unblocked",
                            role=request.form.get("back_role", ""), q=request.form.get("back_q", "")))


@main.route("/choose-city", methods=["GET", "POST"])
def choose_city():
    if request.method == "POST":
        city = request.form.get("city", "")
        if city in CITIES:
            session["city"] = city
            if session.get("user_id"):
                target = url_for("main.dashboard")
            else:
                target = request.form.get("next") or url_for("main.home")
                if not target.startswith("/") or target.startswith("//"):
                    target = url_for("main.home")
            resp = redirect(target)
            resp.set_cookie("maskan_city", city, max_age=60 * 60 * 24 * 365,
                            samesite="Lax")
            return resp

    counts = {c: 0 for c in CITIES}
    for p in get_properties():
        if p["city"] in counts:
            counts[p["city"]] += 1
    return render_template("choose_city.html", counts=counts,
                           welcome=request.args.get("welcome") == "1",
                           next_url=request.args.get("next", ""))


@main.route("/logout")
def logout():
    # Start again from the default theme: forget the city as well.
    session.clear()
    resp = redirect(url_for("main.home"))
    resp.delete_cookie("maskan_city")
    return resp


@main.route("/lead/<int:inquiry_id>/status", methods=["POST"])
def lead_status(inquiry_id):
    # Only a logged-in agent may change a lead's status.
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))

    agent_id = get_agent_id(session["user_id"])
    update_lead_status(inquiry_id, agent_id, request.form.get("status", ""))
    # Go back to the page the agent came from (only inside this site).
    nxt = request.form.get("next", "")
    if not nxt.startswith("/") or nxt.startswith("//"):
        nxt = url_for("main.dashboard")
    return redirect(nxt)


@main.route("/dashboard/add-property", methods=["GET", "POST"])
def add_property_page():
    # Only a logged-in agent may add a property.
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))

    error = None
    form = {}

    if request.method == "POST":
        form = request.form
        title = form.get("title", "").strip()
        address = form.get("address", "").strip()
        description = form.get("description", "").strip()
        ptype = form.get("type", "")
        purpose = form.get("purpose", "")
        city = form.get("city", "")

        try:
            price = float(form.get("price", ""))
            area = float(form.get("area") or 0)
            beds = int(form.get("beds") or 0)
            baths = int(form.get("baths") or 0)
        except ValueError:
            error = "Please enter valid numbers for price, area, bedrooms and bathrooms."
        else:
            if not title or not address:
                error = "Title and address are required."
            elif price <= 0:
                error = "Price must be greater than zero."
            elif ptype not in ("House", "Flat", "Plot") or purpose not in ("sale", "rent"):
                error = "Please choose a valid type and purpose."
            elif city not in CITIES:
                error = "Please choose a valid city."
            else:
                agent_id = get_agent_id(session["user_id"])
                new_id = add_property(agent_id, title, description, ptype, purpose,
                                      price, area, beds, baths, address, city)
                if new_id:
                    feat.save_photos(new_id, request.files.getlist("photos"))
                    return redirect(url_for("main.dashboard", added=1))
                error = "Could not save the property. Please try again."

    return render_template("add_property.html", error=error, form=form, cities=CITIES,
                           photos=[], max_photos=feat.MAX_PHOTOS)


@main.route("/favorite/<int:property_id>", methods=["POST"])
def favorite(property_id):
    if session.get("role") != "client":
        return jsonify(error="login"), 401
    if get_property(property_id) is None:
        abort(404)
    return jsonify(saved=feat.toggle_saved(session["user_id"], property_id))


@main.route("/favorites")
def favorites_page():
    if session.get("role") != "client":
        return redirect(url_for("main.login"))
    ids = feat.saved_ids(session["user_id"])
    items = [p for p in get_properties() if p["id"] in ids]
    return render_template("favorites.html", items=items)


@main.route("/dashboard/properties")
def my_properties_page():
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))
    agent_id = get_agent_id(session["user_id"])
    return render_template("my_properties.html", items=acc.my_properties(agent_id),
                           msg=request.args.get("msg"))


@main.route("/dashboard/property/<int:property_id>/edit", methods=["GET", "POST"])
def edit_property_page(property_id):
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))
    agent_id = get_agent_id(session["user_id"])
    prop = acc.get_own_property(property_id, agent_id)
    if prop is None:
        abort(404)
    if prop["status"] == "hidden":
        return redirect(url_for("main.my_properties_page", msg="hidden"))
    error = None
    form = {"title": prop["title"], "description": prop["description"] or "", "type": prop["type"],
            "purpose": prop["purpose"], "city": prop["city"], "address": prop["address"],
            "price": f"{float(prop['price']):g}", "area": f"{float(prop['area'] or 0):g}",
            "beds": prop["beds"], "baths": prop["baths"]}
    if request.method == "POST":
        form = request.form
        try:
            price = float(form.get("price", ""))
            area = float(form.get("area") or 0)
            beds = int(form.get("beds") or 0)
            baths = int(form.get("baths") or 0)
        except ValueError:
            error = "Please enter valid numbers for price, area, bedrooms and bathrooms."
        else:
            title, address = form.get("title", "").strip(), form.get("address", "").strip()
            ptype, purpose, city = form.get("type", ""), form.get("purpose", ""), form.get("city", "")
            if not title or not address:
                error = "Title and address are required."
            elif price <= 0:
                error = "Price must be greater than zero."
            elif ptype not in ("House", "Flat", "Plot") or purpose not in ("sale", "rent") or city not in CITIES:
                error = "Please choose a valid type, purpose and city."
            else:
                acc.update_property(property_id, agent_id, title, form.get("description", "").strip(),
                                    ptype, purpose, price, area, beds, baths, address, city)
                feat.delete_photos(property_id, request.form.getlist("remove_photo", type=int))
                feat.save_photos(property_id, request.files.getlist("photos"))
                return redirect(url_for("main.my_properties_page", msg="saved"))
    return render_template("add_property.html", error=error, form=form, cities=CITIES, editing=True,
                           photos=feat.photos_for(property_id), max_photos=feat.MAX_PHOTOS)


@main.route("/dashboard/property/<int:property_id>/status", methods=["POST"])
def own_property_status(property_id):
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))
    status = request.form.get("status", "")
    if status not in ("available", "sold", "rented"):
        abort(400)
    acc.set_own_status(property_id, get_agent_id(session["user_id"]), status)
    return redirect(url_for("main.my_properties_page", msg="status"))


@main.route("/dashboard/property/<int:property_id>/delete", methods=["POST"])
def own_property_delete(property_id):
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))
    result = acc.delete_own_property(property_id, get_agent_id(session["user_id"]))
    return redirect(url_for("main.my_properties_page", msg=result))


def _client_dashboard():
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT c.client_id, u.full_name AS name FROM clients c "
        "JOIN users u ON c.user_id = u.user_id WHERE u.user_id = %s",
        (session["user_id"],),
    )
    client = cur.fetchone()
    if client is None:
        cur.close()
        conn.close()
        return redirect(url_for("main.login"))

    cur.execute(
        "SELECT i.inquiry_id, p.property_id, p.title AS property, i.status, "
        "i.created_at, ci.city_name AS city, au.full_name AS agent "
        "FROM inquiries i "
        "JOIN properties p ON i.property_id = p.property_id "
        "JOIN cities ci ON p.city_id = ci.city_id "
        "JOIN agents a ON p.agent_id = a.agent_id "
        "JOIN users au ON a.user_id = au.user_id "
        "WHERE i.client_id = %s ORDER BY i.created_at DESC, i.inquiry_id DESC",
        (client["client_id"],),
    )
    inquiries = cur.fetchall()
    for q in inquiries:
        q["date"] = q["created_at"].strftime("%d %b %Y")

    cur.execute(
        "SELECT p.title AS property, v.viewing_date "
        "FROM viewings v "
        "JOIN inquiries i ON v.inquiry_id = i.inquiry_id "
        "JOIN properties p ON i.property_id = p.property_id "
        "WHERE i.client_id = %s AND v.status = 'Scheduled' ORDER BY v.viewing_date",
        (client["client_id"],),
    )
    viewings = cur.fetchall()
    for v in viewings:
        v["when"] = v["viewing_date"].strftime("%a, %d %b, %I:%M %p")
    cur.close()
    conn.close()

    city = _current_city()
    in_city = [p for p in get_properties() if p["city"] == city][:3] if city else []
    deals = get_client_deals(client["client_id"])
    stats = {
        "inquiries": len(inquiries),
        "active": len([q for q in inquiries if q["status"] != "Closed"]),
        "viewings": len(viewings),
    }
    return render_template("client_dashboard.html", client=client, stats=stats,
                           inquiries=inquiries, viewings=viewings,
                            properties=in_city, deals=deals)


@main.route("/dashboard")
def dashboard():
    if not session.get("user_id"):
        return redirect(url_for("main.login"))
    # Pick a city first, so the dashboard has its city theme.
    if not _current_city():
        return redirect(url_for("main.choose_city"))
    if session.get("role") == "client":
        return _client_dashboard()
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))

    agent_id = get_agent_id(session["user_id"])

    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    cur.execute(
        "SELECT u.full_name AS name FROM agents a "
        "JOIN users u ON a.user_id = u.user_id WHERE a.agent_id = %s",
        (agent_id,),
    )
    agent = cur.fetchone()

    cur.execute("SELECT COUNT(*) AS n FROM properties WHERE agent_id = %s", (agent_id,))
    total_properties = cur.fetchone()["n"]
    
    cur.execute("SELECT COUNT(*) AS n FROM deals WHERE agent_id = %s", (agent_id,))
    deals_count = cur.fetchone()["n"]

    cur.execute(
        "SELECT i.inquiry_id, u.full_name AS client, p.title AS property, "
        "u.phone, i.status, i.created_at "
        "FROM inquiries i "
        "JOIN properties p ON i.property_id = p.property_id "
        "JOIN clients c ON i.client_id = c.client_id "
        "JOIN users u ON c.user_id = u.user_id "
        "WHERE p.agent_id = %s ORDER BY i.created_at DESC, i.inquiry_id DESC",
        (agent_id,),
    )
    leads = cur.fetchall()
    for lead in leads:
        lead["date"] = lead["created_at"].strftime("%d %b %Y")

    cur.execute(
        "SELECT u.full_name AS client, p.title AS property, v.viewing_date "
        "FROM viewings v "
        "JOIN inquiries i ON v.inquiry_id = i.inquiry_id "
        "JOIN properties p ON i.property_id = p.property_id "
        "JOIN clients c ON i.client_id = c.client_id "
        "JOIN users u ON c.user_id = u.user_id "
        "WHERE p.agent_id = %s AND v.status = 'Scheduled' "
        "ORDER BY v.viewing_date",
        (agent_id,),
    )
    viewings = cur.fetchall()
    for v in viewings:
        v["when"] = v["viewing_date"].strftime("%a, %d %b, %I:%M %p")

    cur.close()
    conn.close()

    stats = {
        "properties": total_properties,
        "leads": len([l for l in leads if l["status"] != "Closed"]),
        "viewings": len(viewings),
        "deals": deals_count,
    }
    return render_template("dashboard.html", stats=stats, leads=leads,
                           viewings=viewings, agent=agent,
                           added=request.args.get("added") == "1")
    
@main.route("/dashboard/leads")
def leads_page():
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))
    if not _current_city():
        return redirect(url_for("main.choose_city"))

    agent_id = get_agent_id(session["user_id"])
    status = request.args.get("status", "")
    if status not in STATUSES:
        status = ""

    leads, counts = get_leads(agent_id, status)
    return render_template("leads.html", leads=leads, counts=counts,
                           active_status=status, statuses=STATUSES,
                           now_min=datetime.now().strftime("%Y-%m-%dT%H:%M"))
    
    
@main.route("/dashboard/leads/<int:inquiry_id>/viewing", methods=["POST"])
def lead_viewing(inquiry_id):
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))

    try:
        when = datetime.strptime(request.form.get("when", ""), "%Y-%m-%dT%H:%M")
    except ValueError:
        when = None

    agent_id = get_agent_id(session["user_id"])
    if when is None or when < datetime.now():
        result = "bad"
    else:
        result = "ok" if schedule_viewing(inquiry_id, agent_id, when) else "bad"
    return redirect(url_for("main.leads_page", viewing=result))


@main.route("/dashboard/viewings")
def viewings_page():
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))
    if not _current_city():
        return redirect(url_for("main.choose_city"))

    agent_id = get_agent_id(session["user_id"])
    status = request.args.get("status", "Scheduled")
    if status not in VIEWING_STATUSES:
        status = "Scheduled"

    viewings, counts = get_viewings(agent_id, status)
    return render_template("viewings.html", viewings=viewings, counts=counts,
                           active_status=status, statuses=VIEWING_STATUSES)


@main.route("/viewing/<int:viewing_id>/status", methods=["POST"])
def viewing_status(viewing_id):
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))

    agent_id = get_agent_id(session["user_id"])
    update_viewing_status(viewing_id, agent_id, request.form.get("status", ""))
    return redirect(url_for("main.viewings_page"))



@main.route("/dashboard/leads/<int:inquiry_id>/deal", methods=["POST"])
def lead_deal(inquiry_id):
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))

    try:
        amount = float(request.form.get("amount", "").replace(",", ""))
    except ValueError:
        amount = 0

    agent_id = get_agent_id(session["user_id"])
    if amount <= 0:
        return redirect(url_for("main.leads_page", deal="bad"))

    ok, _reason = close_deal(inquiry_id, agent_id, amount)
    if ok:
        return redirect(url_for("main.deals_page", closed=1))
    return redirect(url_for("main.leads_page", deal="bad"))


@main.route("/dashboard/deals")
def deals_page():
    if session.get("role") != "agent":
        return redirect(url_for("main.login"))
    if not _current_city():
        return redirect(url_for("main.choose_city"))

    agent_id = get_agent_id(session["user_id"])
    purpose = request.args.get("purpose", "")
    if purpose not in ("sale", "rent"):
        purpose = ""

    deals, summary = get_deals(agent_id, purpose)
    return render_template("deals.html", deals=deals, summary=summary,
                           purpose=purpose, closed=request.args.get("closed") == "1")