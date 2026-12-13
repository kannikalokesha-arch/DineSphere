import os
import re
import secrets
from datetime import datetime
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_talisman import Talisman
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash

from ai_concierge import ask_ai_concierge
from database import (
    cancel_reservation,
    create_reservation,
    get_occupancy_insights,
    get_reservation,
    get_reservations,
    init_db,
)

load_dotenv()

app = Flask(__name__)

# Trust X-Forwarded-* headers from Nginx reverse proxy
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

# Enforce strong random secret key
secret_key = os.getenv("SECRET_KEY", "").strip()
if not secret_key or secret_key.startswith("replace-this"):
    raise RuntimeError("SECRET_KEY must be configured in the project .env file.")
app.secret_key = secret_key

# Hardened Session Cookies
use_secure_cookie = os.getenv("SESSION_COOKIE_SECURE", "False").lower() == "true"
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=use_secure_cookie,
    PERMANENT_SESSION_LIFETIME=1800,  # 30-minute auto-logout
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,  # 1MB max request size
)

# Security Extensions: CSRF, Rate Limiting, Security Headers
csrf = CSRFProtect(app)
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per day", "60 per hour"],
    storage_uri="memory://",
)

csp = {
    "default-src": "'self'",
    "style-src": ["'self'", "'unsafe-inline'"],
    "script-src": ["'self'", "'unsafe-inline'"],
}
Talisman(
    app,
    force_https=use_secure_cookie,
    content_security_policy=csp,
)

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "").strip()
ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH", "").strip()
if not ADMIN_USERNAME or not ADMIN_PASSWORD_HASH or "$replace_with" in ADMIN_PASSWORD_HASH:
    raise RuntimeError("ADMIN_USERNAME and ADMIN_PASSWORD_HASH must be configured in the project .env file.")

PHONE_REGEX = re.compile(r"^[0-9+\-()\s]{7,20}$")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

init_db()


@app.context_processor
def inject_now():
    return {"current_year": datetime.now().year}


@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    flash("Security token expired or invalid. Please submit the form again.", "error")
    return redirect(url_for("home"))


@app.errorhandler(429)
def ratelimit_handler(e):
    flash("Too many requests. Please wait a moment and try again.", "error")
    return redirect(url_for("home"))


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapped_view


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/book", methods=["POST"])
@limiter.limit("10 per minute")
def book():
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    special_requests = request.form.get("special_requests", "").strip()[:250]
    booking_date = request.form.get("booking_date", "").strip()
    booking_time = request.form.get("booking_time", "").strip()
    guests_raw = request.form.get("guests", "").strip()

    if not all([name, phone, booking_date, booking_time, guests_raw]):
        flash("Please complete all required fields.", "error")
        return redirect(url_for("home"))

    if len(name) < 2 or len(name) > 80:
        flash("Name must be between 2 and 80 characters.", "error")
        return redirect(url_for("home"))

    if not PHONE_REGEX.match(phone):
        flash("Please enter a valid phone number (7–20 digits).", "error")
        return redirect(url_for("home"))

    if email and (len(email) > 120 or not EMAIL_REGEX.match(email)):
        flash("Please enter a valid email address.", "error")
        return redirect(url_for("home"))

    try:
        guests = int(guests_raw)
        start = datetime.strptime(f"{booking_date} {booking_time}", "%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        flash("Please enter a valid date, time, and guest count.", "error")
        return redirect(url_for("home"))

    if guests < 1 or guests > 6:
        flash("Online bookings support 1 to 6 guests per table. Contact us for larger parties.", "error")
        return redirect(url_for("home"))

    if start <= datetime.now():
        flash("Please choose a future date and time.", "error")
        return redirect(url_for("home"))

    reservation, error = create_reservation(
        name=name,
        phone=phone,
        email=email,
        start=start,
        guests=guests,
        special_requests=special_requests,
    )
    if error:
        flash(error, "error")
        return redirect(url_for("home"))

    return render_template("confirmation.html", reservation=reservation)


@app.route("/api/concierge", methods=["POST"])
@limiter.limit("15 per minute")
def api_concierge():
    data = request.get_json(silent=True) or {}
    question = data.get("question", "")
    answer = ask_ai_concierge(question)
    return jsonify({"reply": answer})


@app.route("/concierge")
def concierge():
    return render_template("concierge.html")


@app.route("/admin/login", methods=["GET", "POST"])
@limiter.limit("5 per minute")
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        valid_user = secrets.compare_digest(username, ADMIN_USERNAME)
        valid_pass = check_password_hash(ADMIN_PASSWORD_HASH, password)
        if valid_user and valid_pass:
            session.clear()
            session.permanent = True
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))
        flash("Incorrect username or password.", "error")
    return render_template("admin_login.html")


@app.route("/admin")
@admin_required
def admin_dashboard():
    reservations = get_reservations()
    insights = get_occupancy_insights()
    return render_template("admin_dashboard.html", reservations=reservations, insights=insights)


@app.route("/admin/cancel/<int:reservation_id>", methods=["POST"])
@admin_required
def admin_cancel(reservation_id):
    reservation = get_reservation(reservation_id)
    if not reservation:
        flash("Reservation not found.", "error")
    elif reservation["status"] == "Cancelled":
        flash("This reservation is already cancelled.", "error")
    else:
        cancel_reservation(reservation_id)
        flash("Reservation cancelled.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/health")
@limiter.exempt
def health():
    return {"status": "ok", "application": "DineSphere"}


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", status_code=404, title="Page Not Found",
                           message="The page you requested could not be found."), 404


@app.errorhandler(500)
def server_error(error):
    return render_template("error.html", status_code=500, title="Something Went Wrong",
                           message="Please try again in a moment."), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
