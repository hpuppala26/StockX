"""
StockPulse — AI Routes Blueprint
Endpoints for AI-powered portfolio analysis, earnings predictions,
smart alerts, research chat, and weekly reports.
"""

import logging
from flask import Blueprint, request, jsonify, session

import models
from auth import login_required, get_current_user
from subscription import ai_rate_limited, premium_required, check_ai_limit, is_premium
from services import ai_service as ai
from services import cache

log = logging.getLogger(__name__)
ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")


def _get_portfolio_holdings():
    """Helper to get current portfolio holdings (from app's portfolio route logic)."""
    from app import DUMMY_PORTFOLIO_HOLDINGS
    from services import robinhood_service as rh_svc

    if rh_svc.is_connected():
        rh_holdings = rh_svc.get_holdings()
        if rh_holdings:
            total_equity = sum(h["equity"] for h in rh_holdings)
            holdings = []
            for h in rh_holdings:
                alloc = round((h["equity"] / total_equity * 100) if total_equity > 0 else 0, 1)
                gain_loss = round((h["currentPrice"] - h["avgCost"]) * h["shares"], 2)
                ret_pct = round(((h["currentPrice"] - h["avgCost"]) / h["avgCost"] * 100) if h["avgCost"] > 0 else 0, 2)
                holdings.append({
                    "symbol": h["symbol"],
                    "shares": h["shares"],
                    "avgCost": h["avgCost"],
                    "currentPrice": h["currentPrice"],
                    "allocation": alloc,
                    "returnPct": ret_pct,
                })
            return holdings

    return []


# ──────────────────────────────────────────────
# Status & Usage
# ──────────────────────────────────────────────

@ai_bp.route("/status", methods=["GET"])
@login_required
def ai_status():
    """Get AI service status and usage info."""
    user = request.user
    allowed, remaining, limit = check_ai_limit(user["id"])
    premium = is_premium(user["id"])

    return jsonify({
        "available": ai.is_available(),
        "premium": premium,
        "usage": {
            "remaining": remaining if not premium else "unlimited",
            "limit": limit if not premium else "unlimited",
            "plan": "premium" if premium else "free",
        },
    })


# ──────────────────────────────────────────────
# Portfolio Insights (rate-limited for free users)
# ──────────────────────────────────────────────

@ai_bp.route("/insights", methods=["GET"])
@login_required
@ai_rate_limited
def portfolio_insights():
    """Generate AI portfolio analysis."""
    holdings = _get_portfolio_holdings()
    if not holdings:
        # Don't use AI credits if there's no portfolio
        user = request.user
        allowed, remaining, limit = check_ai_limit(user["id"])
        return jsonify({
            "insights": {
                "insights": [{
                    "type": "opportunity",
                    "title": "Connect Your Portfolio",
                    "detail": "AI Portfolio Coach needs access to your holdings to prioritize insights. Connect your Robinhood account in the Profile menu to unlock personalized recommendations."
                }]
            },
            "usage": {
                "remaining": remaining,
                "limit": limit,
            },
        })

    user = request.user
    risk_profile = user.get("risk_profile", "Moderate")
    result = ai.analyze_portfolio(holdings, risk_profile=risk_profile)

    if not result:
        return jsonify({"error": "AI analysis failed. Please try again."}), 500

    # Add usage info to response
    user = request.user
    allowed, remaining, limit = check_ai_limit(user["id"])

    return jsonify({
        "insights": result,
        "usage": {
            "remaining": remaining,
            "limit": limit,
        },
    })


# ──────────────────────────────────────────────
# Earnings Prediction (premium)
# ──────────────────────────────────────────────

@ai_bp.route("/earnings-prediction/<symbol>", methods=["GET"])
@login_required
@ai_rate_limited
def earnings_prediction(symbol):
    """AI earnings prediction for a specific stock."""
    symbol = symbol.upper()

    # Get earnings data if available
    from app import DUMMY_EARNINGS
    earnings_data = next((e for e in DUMMY_EARNINGS if e["symbol"] == symbol), None)

    result = ai.predict_earnings(
        symbol=symbol,
        company_name=earnings_data["company"] if earnings_data else symbol,
        eps_estimate=earnings_data.get("epsEstimate") if earnings_data else None,
        revenue_estimate=earnings_data.get("revenueEstimate") if earnings_data else None,
    )

    if not result:
        return jsonify({"error": "Prediction failed"}), 500

    return jsonify({"prediction": result, "symbol": symbol})


# ──────────────────────────────────────────────
# Smart Alerts (rate-limited)
# ──────────────────────────────────────────────

@ai_bp.route("/alerts", methods=["GET"])
@login_required
@ai_rate_limited
def smart_alerts():
    """Generate smart alerts based on portfolio + market events."""
    holdings = _get_portfolio_holdings()
    if not holdings:
        return jsonify({"alerts": []})

    # Get recent news and earnings
    from app import DUMMY_NEWS, DUMMY_EARNINGS
    news = cache.cached("news", 30, lambda: DUMMY_NEWS)
    earnings = cache.cached("earnings", 300, lambda: DUMMY_EARNINGS)

    if isinstance(news, dict):
        news = news.get("news", [])

    result = ai.generate_alerts(holdings, news=news, earnings=earnings)

    return jsonify({"alerts": result})


# ──────────────────────────────────────────────
# Research Chat (rate-limited)
# ──────────────────────────────────────────────

@ai_bp.route("/research", methods=["POST"])
@login_required
@ai_rate_limited
def research_chat():
    """Natural language stock research Q&A."""
    data = request.get_json(silent=True) or {}
    query = data.get("query", "").strip()

    if not query:
        return jsonify({"error": "Query is required"}), 400
    if len(query) > 500:
        return jsonify({"error": "Query too long (max 500 chars)"}), 400

    holdings = _get_portfolio_holdings()
    result = ai.research_stock(query, holdings=holdings)

    return jsonify({"response": result, "query": query})


# ──────────────────────────────────────────────
# Weekly Report (rate-limited)
# ──────────────────────────────────────────────

@ai_bp.route("/weekly-report", methods=["GET"])
@login_required
@ai_rate_limited
def weekly_report():
    """Generate weekly portfolio report."""
    holdings = _get_portfolio_holdings()
    result = ai.generate_weekly_report(holdings)

    if not result:
        return jsonify({"error": "Report generation failed"}), 500

    return jsonify({"report": result})


# ──────────────────────────────────────────────
# Upgrade (placeholder for Stripe — for now, auto-activate)
# ──────────────────────────────────────────────

@ai_bp.route("/upgrade", methods=["POST"])
@login_required
def upgrade_to_premium():
    """Activate premium subscription (placeholder — Stripe integration later)."""
    user = request.user
    models.set_subscription(user["id"], plan="premium", status="active")
    log.info("User %s upgraded to premium", user["email"])
    return jsonify({"ok": True, "message": "Premium activated! You now have unlimited AI access."})
