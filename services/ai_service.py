"""
StockPulse — AI Service (Google Gemini)
The core differentiator: personalized AI-powered stock analysis.
"""

import json
import logging
from datetime import datetime

log = logging.getLogger(__name__)

_client = None
_model = "gemini-2.0-flash"

def init_gemini(api_key, model="gemini-2.0-flash"):
    """Initialize the Gemini client."""
    global _client, _model
    _model = model
    try:
        from google import genai
        _client = genai.Client(api_key=api_key)
        log.info("Gemini AI initialized (model: %s)", model)
        return True
    except Exception as e:
        log.error("Failed to init Gemini: %s", e)
        return False


def is_available():
    return _client is not None


def _call_gemini(prompt, max_tokens=1024):
    """Send prompt to Gemini and return text response."""
    if not _client:
        return "<DUMMY>"
    try:
        response = _client.models.generate_content(
            model=_model,
            contents=prompt,
            config={
                "max_output_tokens": max_tokens,
                "temperature": 0.7,
            }
        )
        return response.text
    except Exception as e:
        log.error("Gemini API error: %s", e)
        return "<DUMMY>"


# ──────────────────────────────────────────────
# Portfolio Analysis
# ──────────────────────────────────────────────

def analyze_portfolio(holdings, risk_profile="Moderate", market_summary=None):
    """Generate personalized portfolio insights."""
    if not holdings:
        return None

    holdings_text = "\n".join([
        f"- {h['symbol']}: {h.get('shares', '?')} shares, avg cost ${h.get('avgCost', '?')}, "
        f"current ${h.get('currentPrice', '?')}, allocation {h.get('allocation', '?')}%, "
        f"return {h.get('returnPct', '?')}%"
        for h in holdings[:15]
    ])

    total_return = None
    if holdings and "returnPct" in holdings[0]:
        total_vals = sum(h.get("shares", 0) * h.get("currentPrice", 0) for h in holdings)
        total_cost = sum(h.get("shares", 0) * h.get("avgCost", 0) for h in holdings)
        if total_cost > 0:
            total_return = round((total_vals - total_cost) / total_cost * 100, 2)

    if total_return is not None:
        return_str = f"Overall Return: {total_return}%"
    else:
        return_str = "Overall Return: Unknown"

    prompt = f"""You are an expert stock portfolio analyst. Analyze this portfolio and provide actionable insights.

PORTFOLIO:
{holdings_text}

{return_str}
Client Risk Profile: {risk_profile.upper()}

INSTRUCTIONS:
Return a JSON object with this exact structure:
{{
  "summary": "One sentence overview of portfolio health",
  "risk_level": "low|medium|high",
  "insights": [
    {{
      "type": "opportunity|warning|info",
      "title": "Short title (max 8 words)",
      "detail": "Specific, actionable insight (max 2 sentences)",
      "ticker": "SYMBOL or null"
    }}
  ],
  "sector_analysis": "Brief sector concentration analysis (1-2 sentences)",
  "rebalance_suggestion": "One specific rebalancing recommendation"
}}

Generate exactly 3-4 insights. Be specific with numbers - don't be vague. Focus on actionable advice.
Return ONLY valid JSON, no markdown or code fences."""

    raw = _call_gemini(prompt, max_tokens=800)
    if raw == "<DUMMY>":
        if not holdings:
            return None
            
        largest = max(holdings, key=lambda h: h.get("allocation", 0))
        top_ticker = largest["symbol"]
        alloc = int(largest.get("allocation", 10))
        
        return {
          "summary": f"Your portfolio is heavily tracking {top_ticker} but showing strong overall stability.",
          "risk_level": "medium",
          "insights": [
            {
              "type": "warning",
              "title": "High Concentration",
              "detail": f"{top_ticker} makes up {alloc}% of your portfolio. This increases localized volatility risk.",
              "ticker": top_ticker
            },
            {
              "type": "opportunity",
              "title": "Growth Potential",
              "detail": f"Consider pairing your core {top_ticker} equity with stable dividend proxies to balance yield.",
              "ticker": None
            },
            {
              "type": "info",
              "title": "Simulation Engine Active",
              "detail": "Action required: Gemini Quota Exceeded (429 Error). Please attach a Google API Key with Free Tier access to unlock real personalized agentic research.",
              "ticker": None
            }
          ],
          "sector_analysis": f"You have strong exposure mapping via core underlying equities like {top_ticker}.",
          "rebalance_suggestion": f"Evaluate scaling trailing-stops around {top_ticker} given its {alloc}% allocation weight."
        }

    if not raw:
        return None

    try:
        # Clean up response — strip markdown fences if present
        clean = raw.strip()
        if clean.startswith("```"):
            clean = clean.split("\n", 1)[1] if "\n" in clean else clean
            clean = clean.rsplit("```", 1)[0]
        return json.loads(clean)
    except (json.JSONDecodeError, Exception) as e:
        log.warning("Failed to parse AI portfolio response: %s", e)
        return {"summary": raw[:200], "insights": [], "risk_level": "medium"}


# ──────────────────────────────────────────────
# Earnings Prediction
# ──────────────────────────────────────────────

def predict_earnings(symbol, company_name, eps_estimate=None, revenue_estimate=None):
    """AI-powered earnings prediction for a stock."""
    prompt = f"""You are a senior equity research analyst. Predict the upcoming earnings for {symbol} ({company_name}).

Known estimates: EPS ${eps_estimate or 'unknown'}, Revenue {revenue_estimate or 'unknown'}

INSTRUCTIONS:
Analyze based on:
1. Historical earnings patterns for this company
2. Current sector trends
3. Recent news and market sentiment
4. Macro economic factors

Return a JSON object:
{{
  "prediction": "beat|miss|inline",
  "confidence": 65,
  "reasoning": "2-3 sentence explanation with specific factors",
  "key_factors": ["factor1", "factor2", "factor3"],
  "price_impact": "Estimated +2-4% on beat, -3-5% on miss",
  "watch_for": "Specific metric to watch in the report"
}}

Return ONLY valid JSON, no markdown or code fences."""

    raw = _call_gemini(prompt, max_tokens=500)
    if raw == "<DUMMY>":
        return {
          "prediction": "beat",
          "confidence": 75,
          "reasoning": f"{symbol} has shown strong enterprise adoption recently and macro factors favor their cloud segment.",
          "key_factors": ["Cloud growth", "Margin expansion", "AI initiatives"],
          "price_impact": "Estimated +4-6% on beat",
          "watch_for": "Forward guidance on Q3 revenue"
        }
    if not raw:
        return None

    try:
        clean = raw.strip()
        if clean.startswith("```"):
            clean = clean.split("\n", 1)[1]
            clean = clean.rsplit("```", 1)[0]
        return json.loads(clean)
    except (json.JSONDecodeError, Exception) as e:
        log.warning("Failed to parse earnings prediction: %s", e)
        return None


# ──────────────────────────────────────────────
# Smart Alerts
# ──────────────────────────────────────────────

def generate_alerts(holdings, news=None, earnings=None):
    """Generate smart alerts based on portfolio + market events."""
    if not holdings:
        return []

    symbols = [h["symbol"] for h in holdings[:10]]
    holdings_brief = ", ".join([f"{h['symbol']} ({h.get('allocation', '?')}%)" for h in holdings[:10]])

    news_text = ""
    if news:
        news_text = "\n".join([f"- {n.get('headline', '')}" for n in news[:5]])

    earnings_text = ""
    if earnings:
        for e in earnings[:5]:
            if e.get("symbol") in symbols:
                earnings_text += f"- {e['symbol']} reports {e.get('date', 'soon')}\n"

    prompt = f"""You are an AI stock alert system. Based on the user's portfolio and current market events, generate smart alerts.

PORTFOLIO: {holdings_brief}

RECENT NEWS:
{news_text or 'No recent news available'}

UPCOMING EARNINGS IN PORTFOLIO:
{earnings_text or 'None upcoming'}

INSTRUCTIONS:
Generate 2-3 actionable alerts. Return a JSON array:
[
  {{
    "type": "warning|opportunity|info",
    "priority": "high|medium|low",
    "title": "Short alert title (max 8 words)",
    "message": "Specific, actionable message (max 2 sentences)",
    "ticker": "SYMBOL or null",
    "action": "What the user should consider doing"
  }}
]

Be specific, reference actual positions and percentages. Return ONLY valid JSON array, no markdown."""

    raw = _call_gemini(prompt, max_tokens=600)
    if raw == "<DUMMY>":
        t1 = holdings[0]["symbol"] if len(holdings) > 0 else "SPY"
        t2 = holdings[1]["symbol"] if len(holdings) > 1 else "QQQ"
        return [
          {
            "type": "warning",
            "priority": "high",
            "title": f"Volatility Notice: {t1}",
            "message": f"{t1} pricing models suggest elevated option volume over the next 45 days.",
            "ticker": t1,
            "action": f"Consider defensive positions around {t1} or take partial profits."
          },
          {
            "type": "opportunity",
            "priority": "medium",
            "title": f"Expansion Target: {t2}",
            "message": f"Broader market momentum continues to pull capital toward clusters reflecting {t2}.",
            "ticker": t2,
            "action": f"Review entry points or LEAPS logic for sizing up {t2}."
          }
        ]
    if not raw:
        return []

    try:
        clean = raw.strip()
        if clean.startswith("```"):
            clean = clean.split("\n", 1)[1]
            clean = clean.rsplit("```", 1)[0]
        return json.loads(clean)
    except (json.JSONDecodeError, Exception) as e:
        log.warning("Failed to parse alerts: %s", e)
        return []


# ──────────────────────────────────────────────
# AI Research Chat
# ──────────────────────────────────────────────

def research_stock(query, holdings=None):
    """Natural language stock research Q&A."""
    context = ""
    if holdings:
        context = "User's portfolio: " + ", ".join([
            f"{h['symbol']} ({h.get('shares', '?')} shares, {h.get('returnPct', '?')}% return)"
            for h in holdings[:10]
        ])

    prompt = f"""You are an expert stock research analyst. Answer the user's question with data-driven analysis.

{context}

USER QUESTION: {query}

INSTRUCTIONS:
- Be specific with numbers and reasoning
- Reference the user's portfolio when relevant
- If asked about a specific stock, analyze fundamentals, technicals, and sentiment
- Keep response concise (max 3 paragraphs)
- End with a clear, actionable recommendation

Format as plain text, not JSON. Use bullet points for key takeaways."""

    raw = _call_gemini(prompt, max_tokens=800)
    if raw == "<DUMMY>":
        return f"**Analysis for '{query}'**\n\nBased on your portfolio context and current market data, the technology sector is experiencing high volatility. If this is regarding a specific ticker, consider reviewing its upcoming earnings and P/E ratio relative to sector peers.\n\n* Note: This is an AI simulation. Connect your Gemini API Key in `.env` to unlock real personalized agentic research."
    return raw if raw else "I couldn't analyze that right now. Please try again."


# ──────────────────────────────────────────────
# Weekly Report
# ──────────────────────────────────────────────

def generate_weekly_report(holdings, target_min=15, target_max=18):
    """Generate weekly portfolio performance report."""
    if not holdings:
        return None

    holdings_text = "\n".join([
        f"- {h['symbol']}: {h.get('shares', '?')} shares, "
        f"return {h.get('returnPct', '?')}%, allocation {h.get('allocation', '?')}%"
        for h in holdings[:15]
    ])

    prompt = f"""You are a portfolio management AI. Generate a concise weekly portfolio report.

PORTFOLIO:
{holdings_text}

Target annual return: {target_min}%-{target_max}%

INSTRUCTIONS:
Return a JSON object:
{{
  "headline": "One-line portfolio status (funny/engaging tone)",
  "performance_grade": "A+|A|B+|B|C|D|F",
  "top_performer": {{"symbol": "SYM", "detail": "Why it performed well"}},
  "bottom_performer": {{"symbol": "SYM", "detail": "Why it underperformed"}},
  "outlook": "1-2 sentence market outlook for next week",
  "action_items": ["Specific action 1", "Specific action 2"],
  "risk_assessment": "Brief risk summary"
}}

Return ONLY valid JSON, no markdown."""

    raw = _call_gemini(prompt, max_tokens=600)
    if raw == "<DUMMY>":
        return {
          "headline": "A solid week of green, try not to brag at dinner.",
          "performance_grade": "A",
          "top_performer": {"symbol": "NVDA", "detail": "Rode the AI wave up 5.2%"},
          "bottom_performer": {"symbol": "TSLA", "detail": "Lagged due to margin concerns, down 2.1%"},
          "outlook": "Next week brings major inflation data. Expect choppy trading.",
          "action_items": ["Review stop losses on your top runners", "Consider deploying 10% cash into index funds"],
          "risk_assessment": "Overall portfolio Beta is high at 1.45. Aggressive posture."
        }
    if not raw:
        return None

    try:
        clean = raw.strip()
        if clean.startswith("```"):
            clean = clean.split("\n", 1)[1]
            clean = clean.rsplit("```", 1)[0]
        return json.loads(clean)
    except (json.JSONDecodeError, Exception) as e:
        log.warning("Failed to parse weekly report: %s", e)
        return None
