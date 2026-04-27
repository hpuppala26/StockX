"""
StockPulse — Subscription & Premium Gating
Manages free vs premium access and AI usage tracking.
"""

import logging
from functools import wraps
from datetime import datetime, date
from flask import request, jsonify, session

import models

log = logging.getLogger(__name__)


def is_premium(user_id):
    """Check if user has an active premium subscription."""
    sub = models.get_subscription(user_id)
    if not sub:
        return False
    if sub["status"] != "active":
        return False
    if sub["expires_at"]:
        expires = datetime.fromisoformat(sub["expires_at"])
        if expires < datetime.utcnow():
            return False
    return True


def check_ai_limit(user_id):
    """Check if free-tier user has remaining AI calls today.
    Returns (allowed, remaining, limit).
    """
    import config
    if is_premium(user_id):
        return True, 999, 999

    limit = config.AI_FREE_DAILY_LIMIT
    usage = models.get_ai_usage_today(user_id)
    remaining = max(0, limit - usage)
    return remaining > 0, remaining, limit


def increment_ai_usage(user_id):
    """Increment the AI usage counter for today."""
    models.increment_ai_usage(user_id)


def premium_required(f):
    """Decorator that requires premium subscription."""
    @wraps(f)
    def decorated(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Not authenticated"}), 401
        if not is_premium(user_id):
            return jsonify({
                "error": "Premium required",
                "upgrade": True,
                "message": "This feature requires StockPulse Premium ($2/month)."
            }), 403
        return f(*args, **kwargs)
    return decorated


def ai_rate_limited(f):
    """Decorator that enforces AI rate limits (free: 3/day, premium: unlimited)."""
    @wraps(f)
    def decorated(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Not authenticated"}), 401

        allowed, remaining, limit = check_ai_limit(user_id)
        if not allowed:
            return jsonify({
                "error": "Daily AI limit reached",
                "upgrade": True,
                "remaining": 0,
                "limit": limit,
                "message": f"You've used all {limit} free AI insights today. Upgrade to Premium for unlimited access."
            }), 429

        # Execute the function
        result = f(*args, **kwargs)

        # Only increment on success
        if isinstance(result, tuple) and result[1] >= 400:
            return result
        increment_ai_usage(user_id)

        return result
    return decorated
