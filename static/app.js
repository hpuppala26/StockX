/**
 * StockPulse — Frontend Application
 * Fetches live data from yfinance, Finnhub, and Robinhood APIs.
 */

// ── Helpers ──────────────────────────────────
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

function fmt(n, decimals = 2) {
  return n.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

function timeAgo(iso) {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000;
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}

function cls(change) { return change >= 0 ? "up" : "down"; }
function sign(n) { return n >= 0 ? "+" : ""; }

// Colors for donut chart (extended for Robinhood portfolios with many holdings)
const DONUT_COLORS = [
  "#00d4aa", "#448aff", "#ff6b9d", "#ffb347",
  "#a78bfa", "#34d399", "#f472b6", "#fbbf24",
  "#60a5fa", "#f87171", "#4ade80", "#c084fc",
  "#fb923c", "#22d3ee", "#e879f9", "#facc15",
];

// ── Robinhood Status ─────────────────────────
async function loadConnectionStatus() {
  try {
    const res = await fetch("/api/login");
    const data = await res.json();
    const el = $("#rh-status");
    if (data.connected) {
      el.innerHTML = '<span class="dot" style="background:#00e676"></span> RH Connected';
      el.className = "market-status open";
    } else {
      el.innerHTML = '<span class="dot" style="background:var(--text-muted)"></span> RH Offline';
      el.className = "market-status closed";
      el.style.color = "var(--text-muted)";
      el.style.borderColor = "var(--border)";
      el.style.background = "rgba(255,255,255,0.03)";
    }
  } catch (e) {
    console.warn("Could not check RH status", e);
  }
}

// ── Clock ────────────────────────────────────
function updateClock() {
  const now = new Date();
  const opts = { weekday: "short", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" };
  $("#topbar-time").textContent = now.toLocaleDateString("en-US", opts);
}
setInterval(updateClock, 1000);
updateClock();

// ── Sparkline SVG ────────────────────────────
function sparklineSVG(data, color, width = 70, height = 22) {
  const min = Math.min(...data);
  const max = Math.max(...data);
  const range = max - min || 1;
  const step = width / (data.length - 1);

  const points = data.map((v, i) => {
    const x = i * step;
    const y = height - ((v - min) / range) * (height - 4) - 2;
    return `${x},${y}`;
  }).join(" ");

  return `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" fill="none" xmlns="http://www.w3.org/2000/svg">
    <polyline points="${points}" stroke="${color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
    <defs><linearGradient id="sg-${color.replace('#','')}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="${color}" stop-opacity="0.25"/>
      <stop offset="100%" stop-color="${color}" stop-opacity="0"/>
    </linearGradient></defs>
    <polygon points="0,${height} ${points} ${width},${height}" fill="url(#sg-${color.replace('#','')})" />
  </svg>`;
}

// ── Market Summary Strip ─────────────────────
async function loadMarketSummary() {
  const res = await fetch("/api/market-summary");
  const data = await res.json();

  // Update market status
  const statusEl = $("#market-status");
  const statusText = $("#market-status-text");
  statusEl.className = `market-status ${data.status}`;
  statusText.textContent = `Market ${data.status === "open" ? "Open" : "Closed"}`;

  // Render index cards
  const strip = $("#market-strip");
  strip.innerHTML = data.indices.map(idx => `
    <div class="market-card">
      <div class="mc-label">${idx.name}</div>
      <div class="mc-value">${fmt(idx.value)}</div>
      <div class="mc-change ${cls(idx.change)}">
        ${sign(idx.change)}${fmt(idx.change)} (${sign(idx.changePct)}${fmt(idx.changePct)}%)
      </div>
    </div>
  `).join("");
}

// ── News Feed ────────────────────────────────
async function loadNews() {
  try {
    const res = await fetch("/api/news");
    const data = await res.json();

    if (!res.ok || data.error) {
      $("#news-list").innerHTML = `<div class="api-error-card">⚠️ ${data.error || "Failed to load news"}</div>`;
      return;
    }

    $("#news-count").textContent = `${data.news.length} stories`;

    const list = $("#news-list");
    list.innerHTML = data.news.map((item, i) => `
      <div class="news-item" style="animation-delay:${i * 0.05}s">
        <div class="news-meta">
          <span class="news-source">${item.source}</span>
          <span class="news-time">${timeAgo(item.time)}</span>
        </div>
        <div class="news-headline">${item.headline}</div>
        <div class="news-footer">
          <span class="sentiment-badge ${item.sentiment}">${sentimentIcon(item.sentiment)} ${item.sentiment}</span>
          <span class="category-tag">${item.category}</span>
        </div>
      </div>
    `).join("");
  } catch (e) {
    $("#news-list").innerHTML = `<div class="api-error-card">⚠️ Error connecting to server</div>`;
  }
}

function sentimentIcon(s) {
  if (s === "bullish") return "▲";
  if (s === "bearish") return "▼";
  return "●";
}

// ── Stock Watchlist ──────────────────────────
async function loadStocks() {
  try {
    const res = await fetch("/api/stocks");
    const data = await res.json();

    if (!res.ok || data.error) {
      $("#stocks-list").innerHTML = `<div style="padding: 1rem; color: #ff4757; text-align: center;">⚠️ ${data.error || "Failed to load stocks"}</div>`;
      return;
    }

    const list = $("#stocks-list");
    list.innerHTML = `
      <table class="stock-table">
        <thead>
          <tr>
            <th>Symbol</th>
            <th>Price</th>
            <th>Change</th>
            <th>Volume</th>
            <th>Trend</th>
            <th>Rating</th>
          </tr>
        </thead>
        <tbody>
          ${data.stocks.map((s, i) => {
            const color = s.change >= 0 ? "#00e676" : "#ff4757";
            const ratingClass = s.rating.toLowerCase().replace(/\\s/g, "-");
            return `
              <tr style="animation-delay:${i * 0.05}s">
                <td>
                  <div class="stock-symbol">${s.symbol}</div>
                  <div class="stock-name">${s.name}</div>
                </td>
                <td class="stock-price">$${fmt(s.price)}</td>
                <td class="stock-change ${cls(s.change)}">
                  ${sign(s.change)}${fmt(s.change)}<br/>
                  <span style="font-size:0.65rem">${sign(s.changePct)}${fmt(s.changePct)}%</span>
                </td>
                <td class="stock-volume">${s.volume}</td>
                <td class="sparkline-cell">${sparklineSVG(s.sparkline, color)}</td>
                <td><span class="rating-badge ${ratingClass}">${s.rating}</span></td>
              </tr>
            `;
          }).join("")}
        </tbody>
      </table>
    `;
  } catch (err) {
    $("#stocks-list").innerHTML = `<div style="padding: 1rem; color: #ff4757; text-align: center;">⚠️ API Engine Error</div>`;
  }
}

// ── Earnings Calendar ────────────────────────
async function loadEarnings() {
  try {
    const res = await fetch("/api/earnings");
    const data = await res.json();

    if (!res.ok || data.error) {
      $("#earnings-list").innerHTML = `<div style="padding: 1rem; color: #ff4757; text-align: center;">⚠️ ${data.error || "Failed to load calendar"}</div>`;
      return;
    }

    $("#earnings-count").textContent = `${data.earnings.length} upcoming`;

    const list = $("#earnings-list");
    list.innerHTML = data.earnings.map((e, i) => {
      const icon = e.prediction === "bullish" ? "🟢" : e.prediction === "bearish" ? "🔴" : "🟡";
      const dateStr = new Date(e.date + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" });
      return `
        <div class="earnings-card" style="animation-delay:${i * 0.06}s">
          <div class="earnings-card-header">
            <div>
              <div class="earnings-symbol">${e.symbol}</div>
              <div class="earnings-company">${e.company}</div>
            </div>
            <span class="prediction-badge ${e.prediction}">${icon} ${e.prediction}</span>
          </div>
          <div class="earnings-details">
            <div class="earnings-detail">
              <div class="ed-label">Date</div>
              <div class="ed-value">${dateStr}</div>
            </div>
            <div class="earnings-detail">
              <div class="ed-label">EPS Est.</div>
              <div class="ed-value">$${fmt(e.epsEstimate)}</div>
            </div>
            <div class="earnings-detail">
              <div class="ed-label">Revenue</div>
              <div class="ed-value">${e.revenueEstimate}</div>
            </div>
          </div>
          <div class="earnings-rationale">${e.rationale}</div>
          <div class="confidence-bar">
            <div class="fill ${e.prediction}" style="width:${e.confidence}%"></div>
          </div>
        </div>
      `;
    }).join("");
  } catch (err) {
    $("#earnings-list").innerHTML = `<div style="padding: 1rem; color: #ff4757; text-align: center;">⚠️ API Engine Error</div>`;
  }
}

// ── Portfolio ────────────────────────────────
async function loadPortfolio() {
  const res = await fetch("/api/portfolio");
  const data = await res.json();

  if (data.error === "not_connected") {
    $("#portfolio-donut").innerHTML = `
      <div style="grid-column: 1 / -1; display:flex; flex-direction:column; align-items:center; justify-content:center; padding: 4rem 2rem; background:rgba(0,0,0,0.2); border-radius:var(--radius-lg); border:1px dashed var(--border); text-align:center;">
        <div style="font-size:3rem; margin-bottom:1rem;">🏦</div>
        <h2 style="margin-bottom:0.5rem">Welcome to StockPulse!</h2>
        <p style="color:var(--text-muted); max-width:400px; margin-bottom:2rem;">Connect your brokerage account to securely fetch your portfolio, view live analytics, and get personalized AI insights.</p>
        <button class="rh-connect-btn" onclick="openProfile()" style="padding:0.75rem 2rem; font-size:1rem;">Connect Robinhood</button>
      </div>
    `;
    $("#portfolio-holdings").innerHTML = "";
    return;
  }

  const { holdings, summary } = data;

  // Data source badge
  const source = data.source || "robinhood";
  const sourceBadge = '<span class="sentiment-badge bullish" style="margin-left:0.5rem">🟢 LIVE — Robinhood</span>';

  // ── Donut Chart ──
  let cumPct = 0;
  const segments = holdings.map((h, i) => {
    const start = cumPct;
    cumPct += h.allocation;
    return `${DONUT_COLORS[i % DONUT_COLORS.length]} ${start}% ${cumPct}%`;
  });

  const returnColor = summary.totalReturn >= summary.targetMin ? "#00e676" : summary.totalReturn >= 10 ? "#ffb347" : "#ff4757";

  const donutEl = $("#portfolio-donut");
  donutEl.innerHTML = `
    <div class="donut-container">
      <div class="donut-wrapper">
        <div class="donut" style="background: conic-gradient(${segments.join(", ")}); border-radius: 50%;"></div>
        <div class="donut-center" style="width:100px;height:100px;background:var(--bg-card);border-radius:50%;">
          <div class="total-label">Portfolio</div>
          <div class="total-value">$${(summary.totalCurrent / 1000).toFixed(1)}K</div>
          <div class="total-return" style="color:${returnColor}">${sign(summary.totalReturn)}${fmt(summary.totalReturn)}%</div>
        </div>
      </div>
      <div class="donut-legend">
        ${holdings.map((h, i) => `
          <div class="legend-item">
            <span class="legend-dot" style="background:${DONUT_COLORS[i % DONUT_COLORS.length]}"></span>
            <span class="legend-symbol">${h.symbol}</span>
            <span class="legend-pct">${h.allocation}%</span>
          </div>
        `).join("")}
      </div>
      <div class="return-gauge">
        <div class="gauge-header">
          <span class="gauge-title">Return vs Target</span>
          <span class="gauge-value" style="color:${returnColor}">${sign(summary.totalReturn)}${fmt(summary.totalReturn)}%</span>
        </div>
        <div class="gauge-track">
          <div class="gauge-fill" style="width:${Math.min(summary.totalReturn / 25 * 100, 100)}%;background:${returnColor};"></div>
          <div class="gauge-target-zone" style="left:${summary.targetMin / 25 * 100}%;width:${(summary.targetMax - summary.targetMin) / 25 * 100}%;"></div>
        </div>
        <div class="gauge-labels">
          <span>0%</span>
          <span>${summary.targetMin}%</span>
          <span>${summary.targetMax}%</span>
          <span>25%</span>
        </div>
      </div>
    </div>
  `;

  // ── Holdings Table ──
  const holdingsEl = $("#portfolio-holdings");
  holdingsEl.innerHTML = `
    <table class="holdings-table">
      <thead>
        <tr>
          <th>Symbol</th>
          <th>Shares</th>
          <th>Avg Cost</th>
          <th>Current</th>
          <th>Mkt Value</th>
          <th>Gain/Loss</th>
          <th>Return</th>
        </tr>
      </thead>
      <tbody>
        ${holdings.map(h => {
          const glColor = h.gainLoss >= 0 ? "up" : "down";
          return `
            <tr>
              <td><span class="stock-symbol">${h.symbol}</span></td>
              <td style="font-family:var(--font-mono)">${h.shares}</td>
              <td style="font-family:var(--font-mono)">$${fmt(h.avgCost)}</td>
              <td style="font-family:var(--font-mono)">$${fmt(h.currentPrice)}</td>
              <td style="font-family:var(--font-mono)">$${fmt(h.marketValue)}</td>
              <td class="stock-change ${glColor}" style="font-family:var(--font-mono)">${sign(h.gainLoss)}$${fmt(Math.abs(h.gainLoss))}</td>
              <td class="stock-change ${glColor}" style="font-family:var(--font-mono)">${sign(h.returnPct)}${fmt(h.returnPct)}%</td>
            </tr>
          `;
        }).join("")}
      </tbody>
    </table>
    <div style="margin-top:1rem;padding:0.75rem;background:rgba(0,0,0,0.25);border-radius:var(--radius-md);display:flex;justify-content:space-between;align-items:center;">
      <div>
        <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.5px">Total Invested</div>
        <div style="font-family:var(--font-mono);font-weight:600">$${fmt(summary.totalInvested)}</div>
      </div>
      <div>
        <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.5px">Current Value</div>
        <div style="font-family:var(--font-mono);font-weight:600">$${fmt(summary.totalCurrent)}</div>
      </div>
      <div>
        <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.5px">Cash</div>
        <div style="font-family:var(--font-mono);font-weight:600">$${fmt(summary.cash)}</div>
      </div>
      <div>
        <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.5px">Target Zone</div>
        <div style="font-family:var(--font-mono);font-weight:600;color:var(--accent)">${summary.targetMin}% – ${summary.targetMax}%</div>
      </div>
    </div>
  `;
}

// ── Auth & Profile ──────────────────────────
let currentUser = null;

async function checkAuth() {
  try {
    const res = await fetch("/auth/me");
    if (res.status === 401) {
      window.location.href = "/login";
      return false;
    }
    const data = await res.json();
    if (!data.authenticated) {
      window.location.href = "/login";
      return false;
    }
    currentUser = data.user;

    // Show user menu
    const menu = $("#user-menu");
    menu.style.display = "flex";
    $("#user-avatar").textContent = currentUser.name.charAt(0).toUpperCase();
    $("#user-name").textContent = currentUser.name.split(" ")[0];

    return true;
  } catch (e) {
    window.location.href = "/login";
    return false;
  }
}

function openProfile() {
  const modal = $("#profile-modal");
  modal.classList.add("open");
  loadProfile();
}

function closeProfile() {
  $("#profile-modal").classList.remove("open");
}

// Close modal on overlay click
document.addEventListener("click", (e) => {
  if (e.target.id === "profile-modal") closeProfile();
  
  // Close hamburger menu when clicking outside
  const dropdown = $("#hamburger-dropdown");
  const btn = e.target.closest(".hamburger-btn");
  if (dropdown && dropdown.classList.contains("open") && !btn && !e.target.closest(".hamburger-dropdown")) {
    dropdown.classList.remove("open");
  }
});

function toggleNav() {
  $("#hamburger-dropdown").classList.toggle("open");
}

async function updateRiskProfile(event) {
  const newRisk = event.target.value;
  try {
    const res = await fetch("/api/profile/risk-profile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ risk_profile: newRisk })
    });
    
    if (res.ok) {
      // Update UI Target Badge
      const badge = $("#portfolio-target-badge");
      if (badge) {
        if (newRisk === "Conservative") badge.textContent = "TARGET 5-8%";
        else if (newRisk === "Aggressive") badge.textContent = "TARGET 15-25%";
        else badge.textContent = "TARGET 10-15%";
      }
      
      // Clear AI cache to regenerate insights with new profile
      sessionStorage.removeItem("ai_insights_cache");
      loadAIInsights();
    }
  } catch (e) {
    console.error("Failed to update risk profile", e);
  }
}

async function loadProfile() {
  try {
    const res = await fetch("/api/profile");
    if (!res.ok) return;
    const data = await res.json();

    $("#profile-name").textContent = data.user.name;
    $("#profile-email").textContent = data.user.email;
    $("#profile-joined").textContent = data.user.createdAt
      ? new Date(data.user.createdAt).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })
      : "—";

    const riskSelect = $("#user-risk-profile");
    if (riskSelect) {
      riskSelect.value = data.user.riskProfile || "Moderate";
      
      const badge = $("#portfolio-target-badge");
      if (badge) {
        if (data.user.riskProfile === "Conservative") badge.textContent = "TARGET 5-8%";
        else if (data.user.riskProfile === "Aggressive") badge.textContent = "TARGET 15-25%";
        else badge.textContent = "TARGET 10-15%";
      }
    }

    // Robinhood section
    const area = $("#rh-connect-area");
    if (data.robinhood.connected) {
      area.innerHTML = `
        <div class="rh-connected">
          <div class="rh-connected-info">
            <span class="rh-connected-dot"></span>
            <span style="font-size:0.85rem;font-weight:600">Connected</span>
            <span style="font-size:0.7rem;color:var(--text-muted)">${
              data.robinhood.connectedAt
                ? new Date(data.robinhood.connectedAt).toLocaleDateString()
                : ""
            }</span>
          </div>
          <button class="rh-disconnect-btn" onclick="disconnectRH()">Disconnect</button>
        </div>
      `;
    } else {
      area.innerHTML = `
        <div class="rh-connect-form" id="rh-form">
          <input type="email" id="rh-email" placeholder="Robinhood email" />
          <input type="password" id="rh-password" placeholder="Robinhood password" />
          <button class="rh-connect-btn" onclick="connectRH()">🔗 Connect Robinhood</button>
          <div class="rh-note">
            Your Robinhood credentials are secured with AES-256 encryption. We never store them in plain text.
          </div>
        </div>
      `;
    }
  } catch (e) {
    console.error("Profile load failed", e);
  }

  // Load subscription info
  try {
    const subRes = await fetch("/api/profile/subscription");
    if (subRes.ok) {
      const sub = await subRes.json();
      const area = $("#sub-area");
      if (sub.premium) {
        area.innerHTML = `
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <div>
              <div style="font-weight:700; color:var(--accent);">💎 Premium Plan</div>
              <div style="font-size:0.7rem; color:var(--text-muted); margin-top:0.25rem;">
                Active since ${sub.startedAt ? new Date(sub.startedAt).toLocaleDateString() : "—"}
              </div>
            </div>
            <span class="sentiment-badge bullish">ACTIVE</span>
          </div>
          <div style="margin-top:0.75rem; font-size:0.8rem; color:var(--text-secondary);">Unlimited AI insights, alerts & research chat</div>
          <button class="rh-disconnect-btn" style="margin-top:0.75rem;" onclick="confirmCancelSubscription()">Cancel Subscription</button>
        `;
      } else {
        area.innerHTML = `
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <div>
              <div style="font-weight:700;">Free Plan</div>
              <div style="font-size:0.7rem; color:var(--text-muted); margin-top:0.25rem;">3 AI insights per day</div>
            </div>
            <span class="sentiment-badge neutral">FREE</span>
          </div>
          <button class="rh-connect-btn" style="margin-top:0.75rem; width:100%;" onclick="closeProfile(); upgradePremium();">Upgrade to Premium — $2/mo</button>
        `;
      }
    }
  } catch(e) {}
}

async function connectRH() {
  const email = $("#rh-email").value;
  const password = $("#rh-password").value;
  if (!email || !password) return;

  const btn = $(".rh-connect-btn");
  btn.disabled = true;
  btn.textContent = "Connecting...";

  try {
    const res = await fetch("/api/profile/connect-robinhood", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rh_email: email, rh_password: password }),
    });
    const data = await res.json();
    const msgEl = $("#profile-message");

    if (res.ok) {
      msgEl.className = "modal-message success";
      msgEl.textContent = data.message || "Robinhood connected!";
      await fetch("/api/sync", { method: "POST" }); // Invalidate Python Cache
      loadProfile();
      loadConnectionStatus();
      loadAll();
    } else {
      msgEl.className = "modal-message error";
      msgEl.textContent = data.error || "Connection failed";
      btn.disabled = false;
      btn.textContent = "🔗 Connect Robinhood";
    }
  } catch (e) {
    btn.disabled = false;
    btn.textContent = "🔗 Connect Robinhood";
  }
}

async function disconnectRH() {
  try {
    const res = await fetch("/api/profile/disconnect-robinhood", { method: "POST" });
    const data = await res.json();
    const msgEl = $("#profile-message");
    if (res.ok) {
      msgEl.className = "modal-message success";
      msgEl.textContent = "Robinhood disconnected.";
      await fetch("/api/sync", { method: "POST" }); // Invalidate Python Cache
      loadProfile();
      loadConnectionStatus();
      loadAll();
    }
  } catch (e) {
    console.error("Disconnect failed", e);
  }
}

async function handleLogout() {
  await fetch("/auth/logout", { method: "POST" });
  window.location.href = "/login";
}

// ── AI Premium Features ──────────────────────

async function loadSmartAlerts() {
  const container = $("#smart-alerts-container");
  
  // sessionStorage caching removed to prevent ghost API states

  try {
    const res = await fetch("/api/ai/alerts");
    if (!res.ok) {
      if (res.status === 403 || res.status === 429) {
        container.innerHTML = `
          <div class="smart-alert">
            <div class="smart-alert-icon">✨</div>
            <div class="smart-alert-content">
              <div class="smart-alert-title">AI Smart Alerts available with Premium</div>
              <div class="smart-alert-msg">Upgrade to get real-time portfolio alerts powered by Gemini AI. <a href="#" onclick="upgradePremium(); return false;">Upgrade Now</a></div>
            </div>
          </div>`;
      }
      return;
    }
    const data = await res.json();
    if (!data.alerts || data.alerts.length === 0) {
      container.innerHTML = "";
      return;
    }

    const html = data.alerts.map(a => `
      <div class="smart-alert ${a.type}">
        <div class="smart-alert-icon">${a.type === 'opportunity' ? '🎯' : a.type === 'warning' ? '⚠️' : '💡'}</div>
        <div class="smart-alert-content">
          <div class="smart-alert-title">
            ${a.title}
            ${a.ticker ? `<span class="smart-alert-ticker">${a.ticker}</span>` : ''}
          </div>
          <div class="smart-alert-msg">${a.message} <br/><strong style="color:var(--accent)">Action:</strong> ${a.action}</div>
        </div>
      </div>
    `).join("");
    
    container.innerHTML = html;
    container.innerHTML = html;

  } catch (e) {
    console.warn("Failed to load smart alerts", e);
  }
}

async function loadAIInsights() {
  const area = $("#ai-insights-area");
  
  function updateUsageBadge(usage) {
    if (!usage) return;
    const badge = $("#ai-usage-badge");
    if (usage.limit === 999) {
      badge.textContent = "AI PREMIUM (UNLIMITED)";
      badge.style.background = "linear-gradient(135deg, #a78bfa 0%, #c084fc 100%)";
    } else {
      badge.textContent = `FREE AI: ${usage.remaining}/${usage.limit} LEFT TODAY`;
      badge.style.background = "rgba(167, 139, 250, 0.2)";
      badge.style.color = "#c084fc";
    }
  }

  try {
    const res = await fetch("/api/ai/insights");
    const data = await res.json();
    
    updateUsageBadge(data.usage);

    if (!res.ok) {
      area.innerHTML = `
        <div class="premium-cta">
          <h3>💎 Unlock AI Portfolio Coach</h3>
          <p>${data.message || "Get personalized AI insights for your portfolio."}</p>
          <button onclick="upgradePremium()">Upgrade to Premium ($2/mo)</button>
        </div>`;
      return;
    }

    if (!data.insights || !data.insights.insights) {
      area.innerHTML = `<div style="padding:1rem;color:var(--text-muted)">No AI insights available right now.</div>`;
      return;
    }

    area.innerHTML = data.insights.insights.map(i => `
      <div class="ai-insight-card">
        <div class="ai-insight-header">
          <span class="ai-insight-type ${i.type}">${i.type}</span>
          ${i.ticker ? `<span class="stock-symbol">${i.ticker}</span>` : ''}
        </div>
        <div class="ai-insight-title">${i.title}</div>
        <div class="ai-insight-detail">${i.detail}</div>
      </div>
    `).join("") + `<button class="refresh-insights-btn" onclick="refreshAIInsights()" style="margin-top:0.75rem;padding:0.5rem 1rem;border:1px solid var(--border);background:transparent;color:var(--text-secondary);border-radius:8px;cursor:pointer;font-size:0.75rem;width:100%;transition:all 0.2s;">🔄 Refresh Insights</button>`;

  } catch (e) {
    area.innerHTML = `<div style="padding:1rem;color:var(--bearish)">Failed to load AI insights.</div>`;
    console.warn("Failed to load AI insights", e);
  }
}

async function refreshAIInsights() {
  sessionStorage.removeItem("ai_insights_cache");
  sessionStorage.removeItem("ai_alerts_cache");
  await loadAIInsights();
  await loadSmartAlerts();
}

// ── Chat Widget ─────────────────────────────

function toggleChat() {
  const chat = $("#chat-widget");
  chat.classList.toggle("open");
  if (chat.classList.contains("open")) {
    setTimeout(() => $("#chat-input").focus(), 300);
  }
}

function handleChatEnter(e) {
  if (e.key === "Enter") sendChatMessage();
}

async function sendChatMessage() {
  const input = $("#chat-input");
  const text = input.value.trim();
  if (!text) return;

  const msgs = $("#chat-messages");
  
  // Add user message
  msgs.innerHTML += `<div class="chat-msg user">${text}</div>`;
  input.value = "";
  msgs.scrollTop = msgs.scrollHeight;

  // Add loading
  const loadId = "load-" + Date.now();
  msgs.innerHTML += `<div class="chat-msg ai" id="${loadId}">Analyzing... <span class="pulse-dot" style="display:inline-block;width:6px;height:6px;margin-left:4px"></span></div>`;
  msgs.scrollTop = msgs.scrollHeight;

  try {
    const res = await fetch("/api/ai/research", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: text })
    });
    
    const data = await res.json();
    const loadMsg = $("#" + loadId);
    
    if (res.ok && data.response) {
      // Basic markdown to HTML
      let html = data.response
        .replace(/\n\n/g, '<br/><br/>')
        .replace(/\n/g, '<br/>')
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>');
      
      loadMsg.innerHTML = html;
    } else {
      loadMsg.innerHTML = `<em>${data.message || data.error || "Failed to get AI response."}</em>`;
      if (data.upgrade) {
        loadMsg.innerHTML += `<br/><br/><button onclick="upgradePremium()" style="background:#a78bfa;color:#fff;border:none;padding:4px 8px;border-radius:4px;cursor:pointer;font-size:0.75rem">Upgrade to Premium</button>`;
      }
    }
  } catch (e) {
    $("#" + loadId).innerHTML = `<em>Error connecting to AI service.</em>`;
  }
  msgs.scrollTop = msgs.scrollHeight;
}

function openPaymentModal() {
  const modal = $("#payment-modal");
  modal.classList.add("open");
}

function closePaymentModal() {
  $("#payment-modal").classList.remove("open");
}

// Close payment modal on overlay click
document.addEventListener("click", (e) => {
  if (e.target.id === "payment-modal") closePaymentModal();
});

function formatCardNumber(input) {
  let v = input.value.replace(/\D/g, "").substring(0, 16);
  input.value = v.replace(/(\d{4})(?=\d)/g, "$1 ");
}

function formatExpiry(input) {
  let v = input.value.replace(/\D/g, "").substring(0, 4);
  if (v.length >= 3) v = v.substring(0, 2) + "/" + v.substring(2);
  input.value = v;
}

async function processPayment() {
  const card = $("#pay-card").value.replace(/\s/g, "");
  const expiry = $("#pay-expiry").value;
  const cvv = $("#pay-cvv").value;
  const name = $("#pay-name").value.trim();

  if (card.length < 16 || !expiry || cvv.length < 3 || !name) {
    $("#payment-error").textContent = "Please fill all fields correctly.";
    $("#payment-error").style.display = "block";
    return;
  }

  const btn = $("#pay-btn");
  btn.disabled = true;
  btn.innerHTML = '<span class="auth-btn-spinner" style="display:inline-block;position:relative;top:0;left:0;margin:0"></span>';
  $("#payment-error").style.display = "none";

  // Simulate 1.5s processing delay
  await new Promise(r => setTimeout(r, 1500));

  try {
    const res = await fetch("/api/ai/upgrade", { method: "POST" });
    const data = await res.json();
    if (res.ok) {
      // Clear AI caches so fresh data loads
      sessionStorage.removeItem("ai_insights_cache");
      sessionStorage.removeItem("ai_alerts_cache");

      // Show success state
      $(".payment-form-content").innerHTML = `
        <div style="text-align:center; padding:2rem 0;">
          <div style="font-size:3rem; margin-bottom:1rem;">\ud83c\udf89</div>
          <h3 style="color:var(--bullish); margin-bottom:0.5rem;">Payment Successful!</h3>
          <p style="color:var(--text-secondary); font-size:0.85rem;">Welcome to StockPulse Premium.<br/>You now have unlimited AI access.</p>
          <button class="auth-btn" style="margin-top:1.5rem; width:100%;" onclick="closePaymentModal(); loadAIInsights(); loadSmartAlerts();">Start Using Premium</button>
        </div>
      `;
    } else {
      $("#payment-error").textContent = "Upgrade failed. Please try again.";
      $("#payment-error").style.display = "block";
      btn.disabled = false;
      btn.innerHTML = 'Pay $2.00';
    }
  } catch (e) {
    $("#payment-error").textContent = "Network error. Please try again.";
    $("#payment-error").style.display = "block";
    btn.disabled = false;
    btn.innerHTML = 'Pay $2.00';
  }
}

function upgradePremium() {
  openPaymentModal();
}

function confirmCancelSubscription() {
  const area = $("#sub-area");
  area.innerHTML = `
    <div style="background: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.2); padding: 1rem; border-radius: 8px;">
      <div style="font-weight:700; color: #ef4444; margin-bottom: 0.5rem;">Cancel Premium?</div>
      <div style="font-size:0.8rem; color:var(--text-secondary); margin-bottom: 1rem;">Are you sure you want to cancel your Premium subscription? You will lose unlimited access to AI insights.</div>
      <div style="display:flex; gap: 0.5rem;">
        <button onclick="loadProfile()" style="flex:1; padding:0.5rem; border-radius:6px; font-weight:600; font-size:0.8rem; background:var(--bg-card); border:1px solid var(--border); color:var(--text-primary); cursor:pointer;">Keep Plan</button>
        <button onclick="cancelSubscription()" id="confirm-cancel-btn" style="flex:1; padding:0.5rem; border-radius:6px; font-weight:600; font-size:0.8rem; background:#ef4444; color:#fff; border:none; cursor:pointer;">Yes, Cancel</button>
      </div>
    </div>
  `;
}

async function cancelSubscription() {
  const btn = $("#confirm-cancel-btn");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Canceling...";
  }
  try {
    const res = await fetch("/api/profile/cancel-subscription", { method: "POST" });
    const data = await res.json();
    if (res.ok) {
      $("#sub-area").innerHTML = `<div style="padding:1rem;color:var(--bullish);text-align:center;">✅ ${data.message}</div>`;
      setTimeout(loadProfile, 2500);
    } else {
      alert("❌ " + (data.error || "Cancel failed"));
      loadProfile();
    }
  } catch(e) {
    alert("Network error.");
    loadProfile();
  }
}

// ── Load All ─────────────────────────────────
async function loadAll() {
  await Promise.all([
    loadConnectionStatus(),
    loadMarketSummary(),
    loadNews(),
    loadStocks(),
    loadEarnings(),
    loadPortfolio()
  ]);
}

// ── Init ─────────────────────────────────────
async function init() {
  const authed = await checkAuth();
  if (!authed) return;
  loadAll();
  loadAIInsights();
  loadSmartAlerts();
  setInterval(loadAll, 30000);
}

init();
