"""
StockPulse — Personalised Stock Analyser
Flask backend with live data from Robinhood, yfinance, and Finnhub.
"""

import logging
from datetime import datetime, timedelta
from flask import Flask, jsonify, request, session, send_from_directory

import config
import models
from services import cache
from services import robinhood_service as rh_svc
from services import market_service as mkt_svc
from auth import auth_bp
from profile import profile_bp
from ai_routes import ai_bp
from services import ai_service as ai

# ── Logging ──
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
log = logging.getLogger("stockpulse")

app = Flask(__name__, static_folder="static", static_url_path="")
app.secret_key = config.SECRET_KEY
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)

# Register blueprints
app.register_blueprint(auth_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(ai_bp)

# ── Default watchlist symbols (used when Robinhood is not connected) ──
DEFAULT_WATCHLIST = [
    "AAPL", "NVDA", "MSFT", "AMZN", "GOOGL",
    "META", "JPM", "V", "UNH", "TSLA",
]


# ──────────────────────────────────────────────
# Dummy Fallback Data (used when APIs are unavailable)
# ──────────────────────────────────────────────

def _ts(minutes_ago):
    return (datetime.utcnow() - timedelta(minutes=minutes_ago)).isoformat() + "Z"

DUMMY_MARKET = {
    "timestamp": datetime.utcnow().isoformat() + "Z",
    "status": "closed",
    "indices": [
        {"name": "S&P 500",  "symbol": "SPX",  "value": 5823.41, "change": 37.12,  "changePct": 0.64},
        {"name": "NASDAQ",   "symbol": "IXIC", "value": 18472.95,"change": 142.87, "changePct": 0.78},
        {"name": "DOW",      "symbol": "DJI",  "value": 42891.30,"change": -52.10, "changePct": -0.12},
        {"name": "VIX",      "symbol": "VIX",  "value": 16.42,   "change": -1.18,  "changePct": -6.70},
    ]
}

DUMMY_NEWS = [
    {"id": 1, "headline": "Fed Signals Potential Rate Cut as Inflation Cools",              "source": "Reuters",     "time": _ts(8),   "sentiment": "bullish", "category": "Macro"},
    {"id": 2, "headline": "NVIDIA Surpasses $3T Market Cap After Blowout Sales",             "source": "Bloomberg",   "time": _ts(22),  "sentiment": "bullish", "category": "Tech"},
    {"id": 3, "headline": "Treasury Yields Slide to 3-Month Low on Weak Jobs Data",          "source": "CNBC",        "time": _ts(35),  "sentiment": "bearish", "category": "Bonds"},
    {"id": 4, "headline": "Apple Announces $110B Share Buyback — Largest in History",         "source": "WSJ",         "time": _ts(48),  "sentiment": "bullish", "category": "Tech"},
    {"id": 5, "headline": "Oil Prices Drop 4% as OPEC+ Agrees to Increase Output",           "source": "FT",          "time": _ts(62),  "sentiment": "bearish", "category": "Energy"},
    {"id": 6, "headline": "Microsoft Azure Revenue Jumps 31% Beating Estimates",              "source": "MarketWatch", "time": _ts(80),  "sentiment": "bullish", "category": "Tech"},
    {"id": 7, "headline": "Regional Banks Rally After Strong Stress Test Results",            "source": "Barron's",    "time": _ts(95),  "sentiment": "bullish", "category": "Finance"},
    {"id": 8, "headline": "China GDP Growth Slows Raising Global Demand Concerns",            "source": "Reuters",     "time": _ts(110), "sentiment": "bearish", "category": "Macro"},
    {"id": 9, "headline": "Tesla Deliveries Miss Expectations — Shares Slide",                "source": "Bloomberg",   "time": _ts(130), "sentiment": "bearish", "category": "Auto"},
    {"id": 10,"headline": "Healthcare Sector Leads S&P 500 Gains on Strong Earnings",        "source": "CNBC",        "time": _ts(145), "sentiment": "bullish", "category": "Health"},
]

DUMMY_STOCKS = [
    {"symbol": "AAPL",  "name": "Apple Inc.",       "price": 227.34, "change": 3.42,  "changePct": 1.53, "volume": "62.1M", "high52": 237.49, "low52": 164.08, "pe": 34.2, "rating": "Strong Buy", "sparkline": [218,220,219,222,225,223,226,224,227]},
    {"symbol": "NVDA",  "name": "NVIDIA Corp.",     "price": 135.72, "change": 6.18,  "changePct": 4.77, "volume": "312.4M","high52": 140.76, "low52": 39.23,  "pe": 72.8, "rating": "Strong Buy", "sparkline": [120,118,125,128,130,127,132,131,136]},
    {"symbol": "MSFT",  "name": "Microsoft Corp.",  "price": 468.35, "change": 5.20,  "changePct": 1.12, "volume": "21.8M", "high52": 475.42, "low52": 366.50, "pe": 37.1, "rating": "Buy",        "sparkline": [440,445,450,448,455,460,458,465,468]},
    {"symbol": "AMZN",  "name": "Amazon.com Inc.",  "price": 198.62, "change": 2.87,  "changePct": 1.47, "volume": "44.3M", "high52": 201.20, "low52": 151.61, "pe": 62.5, "rating": "Strong Buy", "sparkline": [180,183,185,188,190,192,195,194,199]},
    {"symbol": "GOOGL", "name": "Alphabet Inc.",    "price": 182.15, "change": -1.23, "changePct":-0.67, "volume": "25.6M", "high52": 191.75, "low52": 130.67, "pe": 27.3, "rating": "Buy",        "sparkline": [178,180,182,184,183,181,180,182,182]},
]

DUMMY_EARNINGS = [
    {"symbol": "AAPL", "company": "Apple Inc.",      "date": "2026-05-01", "time": "After Close",  "epsEstimate": 1.62, "epsActual": None, "revenueEstimate": "94.5B",  "prediction": "bullish",  "confidence": 82, "rationale": "Strong iPhone pre-orders and Services growth suggest beat."},
    {"symbol": "AMZN", "company": "Amazon.com Inc.", "date": "2026-05-01", "time": "After Close",  "epsEstimate": 1.15, "epsActual": None, "revenueEstimate": "155.2B", "prediction": "bullish",  "confidence": 78, "rationale": "AWS momentum + Prime growth. Ad revenue is the hidden catalyst."},
    {"symbol": "AMD",  "company": "AMD",             "date": "2026-05-06", "time": "After Close",  "epsEstimate": 0.94, "epsActual": None, "revenueEstimate": "7.1B",   "prediction": "neutral",  "confidence": 55, "rationale": "Data centre demand strong but margin pressure vs NVIDIA."},
]

DUMMY_PORTFOLIO_HOLDINGS = [
    {"symbol": "NVDA",  "shares": 45, "avgCost": 98.50,  "currentPrice": 135.72, "allocation": 22},
    {"symbol": "AAPL",  "shares": 60, "avgCost": 178.20, "currentPrice": 227.34, "allocation": 18},
    {"symbol": "MSFT",  "shares": 25, "avgCost": 380.00, "currentPrice": 468.35, "allocation": 16},
    {"symbol": "AMZN",  "shares": 35, "avgCost": 155.40, "currentPrice": 198.62, "allocation": 12},
    {"symbol": "V",     "shares": 20, "avgCost": 255.00, "currentPrice": 289.15, "allocation": 10},
    {"symbol": "JPM",   "shares": 30, "avgCost": 185.75, "currentPrice": 215.90, "allocation": 9},
    {"symbol": "GOOGL", "shares": 25, "avgCost": 142.30, "currentPrice": 182.15, "allocation": 8},
    {"symbol": "UNH",   "shares": 8,  "avgCost": 480.00, "currentPrice": 538.20, "allocation": 5},
]


# ──────────────────────────────────────────────
# Routes
# ──────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/login")
def login_page():
    return send_from_directory("static", "login.html")


@app.route("/api/login", methods=["GET"])
def login_status():
    """Check Robinhood connection status."""
    return jsonify(rh_svc.get_status())


@app.route("/api/market-summary")
def market_summary():
    def _fetch():
        data = mkt_svc.get_market_summary()
        return data if data else {"error": "finnhub_missing", "message": "Valid API Key required via .env"}
    return jsonify(cache.cached("market_summary", config.CACHE_TTL_SECONDS, _fetch))


@app.route("/api/news")
def news():
    def _fetch():
        data = mkt_svc.get_market_news()
        return {"news": data} if data else {"error": "finnhub_missing", "message": "Valid Finnhub API Key required"}
    result = cache.cached("news", config.CACHE_TTL_SECONDS, _fetch)
    return jsonify(result)


@app.route("/api/stocks")
def stocks():
    def _fetch():
        symbols = set(DEFAULT_WATCHLIST)
        if rh_svc.is_connected():
            holdings = rh_svc.get_holdings()
            if holdings:
                symbols = set(h["symbol"] for h in holdings) | symbols
        data = mkt_svc.get_stock_analysis(list(symbols)[:15])
        return {"stocks": data} if data else {"error": "finnhub_missing", "message": "Valid API Key required"}
    
    result = cache.cached("stocks", config.CACHE_TTL_SECONDS, _fetch)
    return jsonify(result)


@app.route("/api/earnings")
def earnings():
    def _fetch():
        data = mkt_svc.get_earnings_calendar()
        return {"earnings": data} if data else {"error": "finnhub_missing", "message": "Valid Finnhub API Key required"}
    result = cache.cached("earnings", config.CACHE_TTL_SECONDS * 10, _fetch)
    return jsonify(result)


@app.route("/api/portfolio")
def portfolio():
    def _fetch():
        # Try Robinhood first
        if rh_svc.is_connected():
            rh_holdings = rh_svc.get_holdings()
            rh_account = rh_svc.get_account_summary()

            if rh_holdings:
                total_equity = sum(h["equity"] for h in rh_holdings)
                holdings = []
                for h in rh_holdings:
                    alloc = round((h["equity"] / total_equity * 100) if total_equity > 0 else 0, 1)
                    gain_loss = round((h["currentPrice"] - h["avgCost"]) * h["shares"], 2)
                    ret_pct = round(((h["currentPrice"] - h["avgCost"]) / h["avgCost"] * 100) if h["avgCost"] > 0 else 0, 2)
                    holdings.append({
                        "symbol":       h["symbol"],
                        "shares":       h["shares"],
                        "avgCost":      h["avgCost"],
                        "currentPrice": h["currentPrice"],
                        "allocation":   alloc,
                        "marketValue":  round(h["equity"], 2),
                        "gainLoss":     gain_loss,
                        "returnPct":    ret_pct,
                    })

                total_invested = sum(h["shares"] * h["avgCost"] for h in holdings)
                total_current = sum(h["marketValue"] for h in holdings)
                total_return = round(((total_current - total_invested) / total_invested * 100) if total_invested > 0 else 0, 2)

                return {
                    "holdings": holdings,
                    "source": "robinhood",
                    "summary": {
                        "totalInvested": round(total_invested, 2),
                        "totalCurrent":  round(total_current, 2),
                        "totalReturn":   total_return,
                        "targetReturn":  17,
                        "targetMin":     15,
                        "targetMax":     18,
                        "cash":          rh_account.get("cash", 0) if rh_account else 0,
                        "buyingPower":   rh_account.get("buyingPower", 0) if rh_account else 0,
                        "lastUpdated":   datetime.utcnow().isoformat() + "Z",
                    }
                }

        # If not connected to Robinhood, user needs to onboard
        return {
            "error": "not_connected",
            "message": "Please connect your Robinhood account to populate your portfolio."
        }
    return jsonify(cache.cached(f"portfolio_{session.get('user_id', 'unknown')}", config.CACHE_TTL_SECONDS, _fetch))


@app.route("/api/sync", methods=["POST"])
def sync():
    """Force-refresh all cached data."""
    cache.invalidate()
    return jsonify({"status": "ok", "message": "Cache cleared — next request will fetch fresh data."})


# ──────────────────────────────────────────────
# Startup
# ──────────────────────────────────────────────

def _startup():
    """Run on boot: init services."""
    # Init database
    models.init_db()

    # Init Gemini
    if config.GEMINI_API_KEY:
        ai.init_gemini(config.GEMINI_API_KEY, config.AI_MODEL)
        log.info("Gemini AI service activated")
    else:
        log.warning("No GEMINI_API_KEY set — AI features will be disabled")

    # Warn if no finnhub key
    if config.FINNHUB_API_KEY:
        mkt_svc.init_finnhub(config.FINNHUB_API_KEY)
    else:
        log.warning("No FINNHUB_API_KEY set — news and earnings will use dummy data")

    # Try Robinhood login from env (legacy, optional)
    if config.ROBINHOOD_EMAIL:
        log.info("Attempting Robinhood login from env...")
        rh_svc.login(config.ROBINHOOD_EMAIL, config.ROBINHOOD_PASSWORD)
    else:
        log.info("Robinhood will be connected per-user via profile")


_startup()

if __name__ == "__main__":
    app.run(debug=config.DEBUG, port=config.PORT)
