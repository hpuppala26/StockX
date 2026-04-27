"""
StockPulse — Auth Blueprint
Handles signup, login, logout, and session management.
"""

import logging
from functools import wraps
from flask import Blueprint, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash

import models

log = logging.getLogger(__name__)
auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

import time
from collections import defaultdict
# Simple in-memory rate limiter: {email: [timestamp1, timestamp2]}
otp_rate_limit = defaultdict(list)

def is_otp_rate_limited(email):
    now = time.time()
    # clean up older than 2 minutes
    otp_rate_limit[email] = [t for t in otp_rate_limit[email] if now - t < 120]
    if len(otp_rate_limit[email]) >= 3:
        return True
    otp_rate_limit[email].append(now)
    return False


# ──────────────────────────────────────────────
# Decorator
# ──────────────────────────────────────────────

def login_required(f):
    """Decorator that returns 401 if user is not logged in."""
    @wraps(f)
    def decorated(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Not authenticated"}), 401
        user = models.get_user_by_id(user_id)
        if not user:
            session.clear()
            return jsonify({"error": "User not found"}), 401
        request.user = user
        return f(*args, **kwargs)
    return decorated


def get_current_user():
    """Get the current logged-in user or None."""
    user_id = session.get("user_id")
    if user_id:
        return models.get_user_by_id(user_id)
    return None


# ──────────────────────────────────────────────
# Routes
# ──────────────────────────────────────────────

import re
import pyotp
from services.email_service import send_otp_email

@auth_bp.route("/signup", methods=["POST"])
def signup():
    data = request.get_json(silent=True) or {}

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    name = data.get("name", "").strip()

    # Validate
    if not email or "@" not in email:
        return jsonify({"error": "Valid email is required"}), 400
        
    password_regex = r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[@$!%*?&])[A-Za-z\d@$!%*?&]{8,}$"
    if not re.match(password_regex, password):
        return jsonify({"error": "Password must be at least 8 characters long and include an uppercase letter, lowercase letter, number, and special character."}), 400

    if not name:
        return jsonify({"error": "Name is required"}), 400

    # Hash password
    pw_hash = generate_password_hash(password)

    # Generate OTP Secret
    otp_secret = pyotp.random_base32()

    # Create user
    user_id = models.create_user(email, pw_hash, name, otp_secret)
    if user_id is None:
        return jsonify({"error": "An account with this email already exists"}), 409

    # Generate the initial PIN to log to console
    totp = pyotp.TOTP(otp_secret, interval=300) # 5 minute validity
    pin = totp.now()

    if is_otp_rate_limited(email):
        log.warning("Rate limit hit for OTP send: %s", email)
    else:
        # Send via email (falls back to console if SMTP not configured)
        sent = send_otp_email(email, pin, name)
        # 🚨 ALWAYS print to console during development so user isn't blocked by Brevo's internal spam filters
        log.info("\n" + "🚀 " * 15)
        log.info("  ⚡ STOCKPULSE OTP: %s", pin)
        log.info("  🎫 (For: %s)", email)
        log.info("🚀 " * 15 + "\n")

    # Return requiring OTP verification
    return jsonify({"ok": True, "requires_otp": True, "user_id": user_id, "email": email}), 201

@auth_bp.route("/resend-otp", methods=["POST"])
def resend_otp():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "").strip().lower()

    if not email:
        return jsonify({"error": "Email is required"}), 400

    user = models.get_user_by_email(email)
    if not user or user.get("is_verified"):
        return jsonify({"error": "Invalid request"}), 400

    if is_otp_rate_limited(email):
        return jsonify({"error": "Too many requests. Please wait 2 minutes."}), 429

    totp = pyotp.TOTP(user["otp_secret"], interval=300)
    pin = totp.now()
    sent = send_otp_email(email, pin, user["name"])
    
    # 🚨 ALWAYS print to console during development
    log.info("\n" + "🚀 " * 15)
    log.info("  ⚡ RESENT STOCKPULSE OTP: %s", pin)
    log.info("  🎫 (For: %s)", email)
    log.info("🚀 " * 15 + "\n")

    return jsonify({"ok": True, "message": "Verification code resent"})

@auth_bp.route("/verify-otp", methods=["POST"])
def verify_otp():
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id")
    pin = data.get("pin", "")

    if not user_id or not pin:
        return jsonify({"error": "Missing info"}), 400

    user = models.get_user_by_id(user_id)
    if not user:
        return jsonify({"error": "Invalid user"}), 400

    totp = pyotp.TOTP(user["otp_secret"], interval=300)
    if not totp.verify(pin):
        return jsonify({"error": "Invalid or expired OTP"}), 401

    models.verify_user(user_id)

    session.clear()
    session["user_id"] = user_id
    session.permanent = True

    log.info("User verified and logged in: %s", user["email"])
    return jsonify({"ok": True, "user": {"id": user["id"], "email": user["email"], "name": user["name"]}})


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    user = models.get_user_by_email(email)
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password"}), 401

    if not user.get("is_verified", True):
        # Legacy accounts (no otp_secret) — auto-verify them
        if not user.get("otp_secret"):
            models.verify_user(user["id"])
        else:
            # Resend OTP for accounts that signed up with the new flow
            if is_otp_rate_limited(email):
                pass
            else:
                totp = pyotp.TOTP(user["otp_secret"], interval=300)
                pin = totp.now()
                sent = send_otp_email(email, pin, user["name"])
                
                # 🚨 ALWAYS print to console during development
                log.info("\n" + "🚀 " * 15)
                log.info("  ⚡ RESENT STOCKPULSE OTP: %s", pin)
                log.info("  🎫 (For: %s)", email)
                log.info("🚀 " * 15 + "\n")

            return jsonify({"error": "Account not verified", "requires_otp": True, "user_id": user["id"], "email": email}), 403

    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True

    log.info("User logged in: %s", email)
    return jsonify({
        "ok": True,
        "user": {"id": user["id"], "email": user["email"], "name": user["name"]},
    })


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@auth_bp.route("/me", methods=["GET"])
def me():
    user = get_current_user()
    if not user:
        return jsonify({"authenticated": False}), 401

    # Check RH connection status
    rh_conn = models.get_rh_connection(user["id"])

    return jsonify({
        "authenticated": True,
        "user": {
            "id": user["id"],
            "email": user["email"],
            "name": user["name"],
            "createdAt": user["created_at"],
        },
        "robinhood": {
            "connected": bool(rh_conn),
            "connectedAt": rh_conn["connected_at"] if rh_conn else None,
        },
    })
