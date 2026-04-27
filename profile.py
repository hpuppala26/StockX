"""
StockPulse — Profile & Robinhood Connect Blueprint
"""

import logging
from flask import Blueprint, request, jsonify, session
from cryptography.fernet import Fernet

import config
import models
from auth import login_required
from services import robinhood_service as rh_svc

log = logging.getLogger(__name__)
profile_bp = Blueprint("profile", __name__, url_prefix="/api/profile")

# ── Encryption helpers ──
_fernet = None

def _get_fernet():
    global _fernet
    if _fernet is None:
        # Derive a Fernet key from SECRET_KEY
        import hashlib, base64
        key = hashlib.sha256(config.SECRET_KEY.encode()).digest()
        _fernet = Fernet(base64.urlsafe_b64encode(key))
    return _fernet


def _encrypt(text):
    return _get_fernet().encrypt(text.encode()).decode()


def _decrypt(token):
    return _get_fernet().decrypt(token.encode()).decode()


# ──────────────────────────────────────────────
# Routes
# ──────────────────────────────────────────────

@profile_bp.route("", methods=["GET"])
@login_required
def get_profile():
    user = request.user
    rh_conn = models.get_rh_connection(user["id"])

    return jsonify({
        "user": {
            "id": user["id"],
            "email": user["email"],
            "name": user["name"],
            "createdAt": user["created_at"],
            "riskProfile": user.get("risk_profile", "Moderate")
        },
        "robinhood": {
            "connected": bool(rh_conn),
            "connectedAt": rh_conn["connected_at"] if rh_conn else None,
            "isActive": rh_svc.is_connected(),
        },
    })


@profile_bp.route("/connect-robinhood", methods=["POST"])
@login_required
def connect_robinhood():
    data = request.get_json(silent=True) or {}
    user = request.user

    rh_email = data.get("rh_email", "").strip()
    rh_password = data.get("rh_password", "")

    if not rh_email or not rh_password:
        return jsonify({"error": "Robinhood email and password are required"}), 400

    # Try to login to Robinhood
    success = rh_svc.login(rh_email, rh_password)

    if not success:
        status = rh_svc.get_status()
        return jsonify({
            "error": f"Robinhood login failed: {status.get('error', 'Unknown error')}. "
                     "If you have MFA, check your terminal for the code prompt."
        }), 400

    # Store encrypted credentials
    models.save_rh_connection(
        user_id=user["id"],
        rh_email_enc=_encrypt(rh_email),
        rh_pass_enc=_encrypt(rh_password),
    )

    log.info("Robinhood connected for user %s", user["email"])
    return jsonify({"ok": True, "message": "Robinhood connected successfully!"})


@profile_bp.route("/disconnect-robinhood", methods=["POST"])
@login_required
def disconnect_robinhood():
    user = request.user

    models.delete_rh_connection(user["id"])

    log.info("Robinhood disconnected for user %s", user["email"])
    return jsonify({"ok": True, "message": "Robinhood disconnected."})


@profile_bp.route("/subscription", methods=["GET"])
@login_required
def get_subscription():
    user = request.user
    sub = models.get_subscription(user["id"])
    if not sub:
        return jsonify({"plan": "free", "status": "active", "premium": False})

    from subscription import is_premium
    premium = is_premium(user["id"])

    return jsonify({
        "plan": sub.get("plan", "free"),
        "status": sub.get("status", "active"),
        "premium": premium,
        "startedAt": str(sub.get("started_at", "")) if sub.get("started_at") else None,
        "expiresAt": str(sub.get("expires_at", "")) if sub.get("expires_at") else None,
    })


@profile_bp.route("/cancel-subscription", methods=["POST"])
@login_required
def cancel_subscription():
    user = request.user
    sub = models.get_subscription(user["id"])
    if not sub or sub.get("status") != "active":
        return jsonify({"error": "No active subscription to cancel"}), 400

    from datetime import datetime, timedelta
    
    started = sub.get("started_at")
    if started:
        if isinstance(started, str):
            try:
                from dateutil.parser import parse
                started = parse(started)
            except:
                started = datetime.utcnow()
    else:
        started = datetime.utcnow()

    # Subscription is valid for 30 days from the start of the billing cycle
    expires = started + timedelta(days=30)

    models.set_subscription(user["id"], plan=sub.get("plan", "premium"), status="cancelled", expires_at=expires)
    log.info("User %s cancelled subscription, expires at %s", user["email"], expires)
    
    expires_str = expires.strftime("%B %d, %Y")
    return jsonify({"ok": True, "message": f"Subscription cancelled. You will retain access until {expires_str}."})

@profile_bp.route("/risk-profile", methods=["POST"])
@login_required
def update_risk():
    data = request.get_json(silent=True) or {}
    user = request.user
    
    risk = data.get("risk_profile", "Moderate")
    if risk not in ["Conservative", "Moderate", "Aggressive"]:
        risk = "Moderate"
        
    models.update_risk_profile(user["id"], risk)
    return jsonify({"ok": True, "message": "Risk profile updated to " + risk})
