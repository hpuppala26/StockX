"""
StockPulse — Robinhood Integration Service
Uses robin_stocks to fetch real portfolio data from Robinhood.
Falls back gracefully if login fails or library is unavailable.
"""

import logging

log = logging.getLogger(__name__)

# Track connection state
_connected = False
_login_error = None

try:
    import robin_stocks.robinhood as rh
    _HAS_ROBIN = True
except ImportError:
    _HAS_ROBIN = False
    log.warning("robin_stocks not installed — Robinhood integration disabled")


def login(email, password):
    """
    Login to Robinhood.  MFA will be prompted in the terminal.
    Returns True on success, False on failure.
    """
    global _connected, _login_error

    if not _HAS_ROBIN:
        _login_error = "robin_stocks library not installed"
        return False

    if not email:
        _login_error = "No Robinhood email configured"
        return False

    try:
        log.info("Logging into Robinhood for %s ...", email)
        rh.login(
            username=email,
            password=password or None,  # Will prompt if None
            expiresIn=86400,            # 24-hour session
            store_session=True,         # Cache session token to ~/.tokens/
        )
        _connected = True
        _login_error = None
        log.info("Robinhood login successful")
        return True
    except Exception as e:
        _connected = False
        _login_error = str(e)
        log.error("Robinhood login failed: %s", e)
        return False


def is_connected():
    """Check whether we have an active Robinhood session."""
    return _connected


def get_status():
    """Return connection status for the frontend."""
    return {
        "connected": _connected,
        "error": _login_error,
        "available": _HAS_ROBIN,
    }


def get_holdings():
    """
    Fetch current holdings from Robinhood.
    Returns list of dicts: {symbol, shares, avgCost, currentPrice, equity, ...}
    Returns None if not connected.
    """
    if not _connected:
        return None

    try:
        raw = rh.build_holdings()
        if not raw:
            return []

        holdings = []
        for symbol, info in raw.items():
            holdings.append({
                "symbol":       symbol,
                "shares":       float(info.get("quantity", 0)),
                "avgCost":      float(info.get("average_buy_price", 0)),
                "currentPrice": float(info.get("price", 0)),
                "equity":       float(info.get("equity", 0)),
                "pctChange":    float(info.get("percent_change", 0)),
                "type":         info.get("type", "stock"),
            })

        # Sort by equity descending
        holdings.sort(key=lambda h: h["equity"], reverse=True)
        return holdings

    except Exception as e:
        log.error("Failed to fetch Robinhood holdings: %s", e)
        return None


def get_account_summary():
    """
    Fetch account-level data from Robinhood.
    Returns dict: {portfolioValue, cash, buyingPower} or None.
    """
    if not _connected:
        return None

    try:
        profile = rh.load_portfolio_profile()
        account = rh.load_account_profile()

        return {
            "portfolioValue": float(profile.get("equity", 0)),
            "cash":           float(account.get("cash", 0)) if account else 0,
            "buyingPower":    float(account.get("buying_power", 0)) if account else 0,
            "lastUpdated":    profile.get("updated_at", ""),
        }
    except Exception as e:
        log.error("Failed to fetch Robinhood account: %s", e)
        return None
