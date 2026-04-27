"""
StockPulse — Market Data Service
Uses yfinance (stock data) + finnhub (news & earnings calendar).
"""

import logging
import time
from datetime import datetime, timedelta

log = logging.getLogger(__name__)

# ── yfinance ──
try:
    import yfinance as yf
    _HAS_YF = True
except ImportError:
    _HAS_YF = False
    log.warning("yfinance not installed")

# ── finnhub ──
try:
    import finnhub
    _HAS_FH = True
except ImportError:
    _HAS_FH = False
    log.warning("finnhub-python not installed")

_fh_client = None


def init_finnhub(api_key):
    """Initialise the Finnhub client with the provided API key."""
    global _fh_client
    if _HAS_FH and api_key:
        _fh_client = finnhub.Client(api_key=api_key)
        log.info("Finnhub client initialised")
    else:
        log.warning("Finnhub not initialised (missing key or library)")


# ─────────────────────────────────────────────
# Market Summary
# ─────────────────────────────────────────────

INDEX_TICKERS = {
    "^GSPC":  {"name": "S&P 500",  "symbol": "SPX"},
    "^IXIC":  {"name": "NASDAQ",   "symbol": "IXIC"},
    "^DJI":   {"name": "DOW",      "symbol": "DJI"},
    "^VIX":   {"name": "VIX",      "symbol": "VIX"},
}


def get_market_summary():
    """Fetch major index quotes via yfinance."""
    if not _HAS_YF:
        return None

    try:
        tickers = yf.Tickers(" ".join(INDEX_TICKERS.keys()))
        indices = []

        for yticker, meta in INDEX_TICKERS.items():
            try:
                info = tickers.tickers[yticker].fast_info
                price = getattr(info, 'last_price', 0) or getattr(info, 'previous_close', 0) or (info.get("lastPrice", 0) if hasattr(info, 'get') else 0)
                prev = getattr(info, 'previous_close', 0) or (info.get("previousClose", 0) if hasattr(info, 'get') else 0)
                change = price - prev if prev else 0
                change_pct = (change / prev * 100) if prev else 0

                indices.append({
                    "name":      meta["name"],
                    "symbol":    meta["symbol"],
                    "value":     round(price, 2),
                    "change":    round(change, 2),
                    "changePct": round(change_pct, 2),
                })
            except Exception as e:
                log.warning("Failed to fetch %s: %s", yticker, e)
                indices.append({
                    "name": meta["name"], "symbol": meta["symbol"],
                    "value": 0, "change": 0, "changePct": 0,
                })

        # Determine market status (US market hours: 9:30-16:00 ET, Mon-Fri)
        from datetime import timezone
        now_utc = datetime.now(timezone.utc)
        # Approximate ET as UTC-4 (EDT)
        now_et = now_utc - timedelta(hours=4)
        market_open = (
            now_et.weekday() < 5 and
            (now_et.hour > 9 or (now_et.hour == 9 and now_et.minute >= 30)) and
            now_et.hour < 16
        )

        return {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "status": "open" if market_open else "closed",
            "indices": indices,
        }
    except Exception as e:
        log.error("Market summary error: %s", e)
        return None


# ─────────────────────────────────────────────
# Stock Analysis
# ─────────────────────────────────────────────

def get_stock_analysis(symbols):
    """
    For each symbol, fetch: quote, 52w range, P/E, volume,
    analyst recommendations, 10-day sparkline via yfinance.
    """
    if not _HAS_YF:
        return None

    results = []
    for sym in symbols:
        try:
            t = yf.Ticker(sym)
            info = t.fast_info

            price = getattr(info, 'last_price', 0) or getattr(info, 'previous_close', 0) or (info.get("lastPrice", 0) if hasattr(info, 'get') else 0)
            prev = getattr(info, 'previous_close', 0) or (info.get("previousClose", 0) if hasattr(info, 'get') else 0)
            change = price - prev if prev else 0
            change_pct = (change / prev * 100) if prev else 0

            # 52-week range
            high52 = getattr(info, 'year_high', 0) or (info.get("yearHigh", 0) if hasattr(info, 'get') else 0)
            low52 = getattr(info, 'year_low', 0) or (info.get("yearLow", 0) if hasattr(info, 'get') else 0)

            # Volume
            vol_raw = getattr(info, 'last_volume', 0) or (info.get("lastVolume", 0) if hasattr(info, 'get') else 0) or 0
            if vol_raw >= 1_000_000:
                volume = f"{vol_raw / 1_000_000:.1f}M"
            elif vol_raw >= 1_000:
                volume = f"{vol_raw / 1_000:.1f}K"
            else:
                volume = str(vol_raw)

            # P/E ratio — need full info for this
            try:
                full_info = t.info
                pe = full_info.get("trailingPE", 0) or full_info.get("forwardPE", 0) or 0
                name = full_info.get("shortName", sym)
                pe = round(pe, 1) if pe else 0
            except Exception:
                pe = 0
                name = sym

            # Analyst recommendations
            rating = "N/A"
            try:
                recs = t.recommendations
                if recs is not None and not recs.empty:
                    latest = recs.iloc[-1]
                    # Try different column names that yfinance might use
                    for col in ["To Grade", "toGrade", "strongBuy", "period"]:
                        if col in latest:
                            if col in ["To Grade", "toGrade"]:
                                rating = str(latest[col])
                            break
                    # If it's the summary format
                    if hasattr(t, 'recommendations_summary') and t.recommendations_summary is not None:
                        rec_sum = t.recommendations_summary
                        if not rec_sum.empty:
                            row = rec_sum.iloc[0]
                            sb = int(row.get("strongBuy", 0))
                            b = int(row.get("buy", 0))
                            h = int(row.get("hold", 0))
                            s = int(row.get("sell", 0))
                            ss = int(row.get("strongSell", 0))
                            total = sb + b + h + s + ss
                            if total > 0:
                                if (sb + b) / total > 0.7:
                                    rating = "Strong Buy"
                                elif (sb + b) / total > 0.5:
                                    rating = "Buy"
                                elif (s + ss) / total > 0.5:
                                    rating = "Sell"
                                else:
                                    rating = "Hold"
            except Exception:
                pass

            # Sparkline — last 10 trading days closing prices
            sparkline = []
            try:
                hist = t.history(period="10d")
                if hist is not None and not hist.empty:
                    sparkline = [round(p, 2) for p in hist["Close"].tolist()]
            except Exception:
                pass

            results.append({
                "symbol":    sym,
                "name":      name,
                "price":     round(price, 2),
                "change":    round(change, 2),
                "changePct": round(change_pct, 2),
                "volume":    volume,
                "high52":    round(high52, 2),
                "low52":     round(low52, 2),
                "pe":        pe,
                "rating":    rating,
                "sparkline": sparkline if sparkline else [price] * 5,
            })

        except Exception as e:
            log.warning("Failed to analyse %s: %s", sym, e)
            results.append({
                "symbol": sym, "name": sym, "price": 0, "change": 0,
                "changePct": 0, "volume": "0", "high52": 0, "low52": 0,
                "pe": 0, "rating": "N/A", "sparkline": [0],
            })

    return results


# ─────────────────────────────────────────────
# Market News (Finnhub)
# ─────────────────────────────────────────────

def get_market_news():
    """Fetch latest market news from Finnhub."""
    if not _fh_client:
        return None

    try:
        raw = _fh_client.general_news("general", min_id=0)
        if not raw:
            return None

        items = []
        for i, article in enumerate(raw[:20]):
            # Derive simple sentiment from headline keywords
            headline = article.get("headline", "")
            sentiment = _simple_sentiment(headline)

            items.append({
                "id":        i + 1,
                "headline":  headline,
                "source":    article.get("source", "Unknown"),
                "time":      datetime.fromtimestamp(article.get("datetime", 0)).isoformat() + "Z",
                "sentiment": sentiment,
                "category":  article.get("category", "general").capitalize(),
                "url":       article.get("url", ""),
                "image":     article.get("image", ""),
            })

        return items
    except Exception as e:
        log.error("News fetch error: %s", e)
        return None


def _simple_sentiment(headline):
    """Basic keyword-based sentiment. Will be replaced by AI later."""
    h = headline.lower()
    bullish_words = ["surge", "rally", "beat", "record", "jump", "gain", "rise",
                     "profit", "growth", "soar", "boost", "upgrade", "bullish",
                     "high", "strong", "outperform", "positive", "buy", "up"]
    bearish_words = ["drop", "fall", "miss", "decline", "loss", "cut", "crash",
                     "sell", "bearish", "weak", "low", "down", "warning",
                     "concern", "fear", "risk", "slide", "plunge", "recession"]

    bull_score = sum(1 for w in bullish_words if w in h)
    bear_score = sum(1 for w in bearish_words if w in h)

    if bull_score > bear_score:
        return "bullish"
    elif bear_score > bull_score:
        return "bearish"
    return "neutral"


# ─────────────────────────────────────────────
# Earnings Calendar (Finnhub + yfinance)
# ─────────────────────────────────────────────

def get_earnings_calendar():
    """Fetch upcoming earnings from Finnhub."""
    if not _fh_client:
        return None

    try:
        today = datetime.now()
        
        entries = []
        # Chunk into 2 smaller date blocks to bypass Finnhub's 1500-result silent truncation threshold
        for offset in [0, 7]:
            d_from = (today + timedelta(days=offset)).strftime("%Y-%m-%d")
            d_to = (today + timedelta(days=offset + 6)).strftime("%Y-%m-%d")
            
            raw = _fh_client.earnings_calendar(
                _from=d_from,
                to=d_to,
                symbol="",
                international=False,
            )
            if raw and "earningsCalendar" in raw:
                entries.extend(raw["earningsCalendar"])
                
        if not entries:
            return None

        major_symbols = {
            "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "GOOG", "BRK.B", "TSLA",
            "LLY", "AVGO", "V", "JPM", "WMT", "UNH", "MA", "PG", "JNJ", "ORCL", "HD",
            "COST", "MRK", "ABBV", "BAC", "CRM", "CVX", "NFLX", "AMD", "PEP", "KO",
            "TMO", "WFC", "DIS", "CSCO", "MCD", "INTC", "QCOM", "IBM", "TXN", "AMGN",
            "SBUX", "GE", "CAT", "BA", "GS", "MS", "HON", "MMM", "UBER", "PYPL",
            "ABNB", "SPOT", "SNOW", "PLTR", "RIVN", "HOOD", "COIN", "CRWD", "DDOG",
            "SQ", "SHOP", "ROKU", "PFE", "T", "VZ", "C", "NKE", "MDT", "SYK"
        }

        results = []
        seen = set()

        # Helper to process an entry and append to results
        def _process_entry(entry):
            if len(results) >= 15:
                return
            sym = entry.get("symbol", "")
            if sym in seen or not sym:
                return
            seen.add(sym)

            eps_est = entry.get("epsEstimate")
            eps_act = entry.get("epsActual")
            rev_est = entry.get("revenueEstimate")

            # Format revenue
            if rev_est and rev_est > 0:
                if rev_est >= 1_000_000_000:
                    rev_str = f"{rev_est / 1_000_000_000:.1f}B"
                elif rev_est >= 1_000_000:
                    rev_str = f"{rev_est / 1_000_000:.1f}M"
                else:
                    rev_str = str(rev_est)
            else:
                rev_str = "N/A"

            # Simple prediction based on recent trend + estimates
            prediction, confidence, rationale = _predict_earnings(sym, eps_est, eps_act)

            results.append({
                "symbol":          sym,
                "company":         sym,  # Will be enriched by yfinance if needed
                "date":            entry.get("date", ""),
                "time":            "Before Open" if entry.get("hour", "") == "bmo" else "After Close",
                "epsEstimate":     round(eps_est, 2) if eps_est else 0,
                "epsActual":       round(eps_act, 2) if eps_act else None,
                "revenueEstimate": rev_str,
                "prediction":      prediction,
                "confidence":      confidence,
                "rationale":       rationale,
            })

        # Phase 1: Filter by major S&P500 / mega-cap companies
        for entry in sorted(entries, key=lambda e: e.get("date", "")):
            if entry.get("symbol") in major_symbols:
                _process_entry(entry)

        # Phase 2: If we didn't find enough major companies, fill with the highest revenue estimates
        if len(results) < 15:
            sorted_by_revenue = sorted(entries, key=lambda e: e.get("revenueEstimate") or 0, reverse=True)
            for entry in sorted_by_revenue:
                if len(results) >= 15:
                    break
                _process_entry(entry)

        # Enrich company names via yfinance
        if _HAS_YF and results:
            for r in results[:10]:  # Limit to avoid rate limits
                try:
                    t = yf.Ticker(r["symbol"])
                    info = t.info
                    if info and "shortName" in info:
                        r["company"] = info["shortName"]
                except Exception:
                    pass

        return results

    except Exception as e:
        log.error("Earnings calendar error: %s", e)
        return None


def _predict_earnings(symbol, eps_estimate, eps_actual):
    """
    Simple heuristic prediction for earnings outcomes.
    Returns (prediction, confidence, rationale).
    """
    if eps_actual is not None and eps_estimate:
        # We have actual results — compare
        if eps_actual > eps_estimate * 1.05:
            return "bullish", 85, f"Beat EPS estimate by {((eps_actual/eps_estimate - 1)*100):.0f}%. Positive momentum likely."
        elif eps_actual < eps_estimate * 0.95:
            return "bearish", 80, f"Missed EPS estimate by {((1 - eps_actual/eps_estimate)*100):.0f}%. Downside pressure expected."
        else:
            return "neutral", 55, "EPS roughly in-line with estimates. Price likely range-bound."

    # No actual yet — use heuristics based on symbol characteristics
    # In a real system, this would be ML-based
    if not eps_estimate or eps_estimate <= 0:
        return "neutral", 40, "Insufficient data for prediction. Monitor closely."

    # Default to neutral with modest confidence
    return "neutral", 50, f"EPS estimate: ${eps_estimate:.2f}. Awaiting results — monitor analyst sentiment."
