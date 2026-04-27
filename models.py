"""
StockPulse — Database Models & Queries
Uses PostgreSQL (via psycopg2) for Vercel compatibility.
"""

import os
import logging
import psycopg2
from psycopg2.extras import DictCursor
import config

log = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# Connection helper
# ──────────────────────────────────────────────

def get_db():
    """Get a database connection with DictCursor for dict-like access."""
    db_url = config.DATABASE_URL
    if not db_url:
        raise ValueError("DATABASE_URL is not set in environment or config.")
        
    if "sslmode=" not in db_url:
        db_url += ("&" if "?" in db_url else "?") + "sslmode=require"
    
    # Strip pgbouncer=true as psycopg2 doesn't recognize it as a valid DSN param
    if "pgbouncer=true" in db_url:
        db_url = db_url.replace("pgbouncer=true", "")
        db_url = db_url.replace("?&", "?").replace("&&", "&").rstrip("?").rstrip("&")
        
    conn = psycopg2.connect(db_url)
    return conn

# ──────────────────────────────────────────────
# Schema init
# ──────────────────────────────────────────────

def init_db():
    """Create tables if they don't exist in PostgreSQL."""
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id              SERIAL PRIMARY KEY,
                email           TEXT UNIQUE NOT NULL,
                password_hash   TEXT NOT NULL,
                name            TEXT NOT NULL,
                is_verified     BOOLEAN DEFAULT FALSE,
                otp_secret      TEXT,
                risk_profile    TEXT DEFAULT 'Moderate',
                created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            
            ALTER TABLE users ADD COLUMN IF NOT EXISTS risk_profile TEXT DEFAULT 'Moderate';

            CREATE TABLE IF NOT EXISTS robinhood_connections (
                id              SERIAL PRIMARY KEY,
                user_id         INTEGER UNIQUE NOT NULL,
                rh_email_enc    TEXT NOT NULL,
                rh_pass_enc     TEXT NOT NULL,
                connected_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active       INTEGER DEFAULT 1,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS subscriptions (
                id              SERIAL PRIMARY KEY,
                user_id         INTEGER UNIQUE NOT NULL,
                plan            TEXT NOT NULL DEFAULT 'free',
                status          TEXT NOT NULL DEFAULT 'active',
                started_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expires_at      TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS ai_usage (
                id              SERIAL PRIMARY KEY,
                user_id         INTEGER NOT NULL,
                usage_date      TEXT NOT NULL,
                count           INTEGER DEFAULT 1,
                UNIQUE(user_id, usage_date),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
        """)
    conn.commit()
    conn.close()
    log.info("PostgreSQL database initialized successfully.")

# ──────────────────────────────────────────────
# User queries
# ──────────────────────────────────────────────

def create_user(email, password_hash, name, otp_secret):
    """Insert a new user. Returns user id or None if email exists."""
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (email, password_hash, name, otp_secret, is_verified) VALUES (%s, %s, %s, %s, FALSE) RETURNING id",
                (email.lower().strip(), password_hash, name.strip(), otp_secret),
            )
            user_id = cur.fetchone()[0]
        conn.commit()
        return user_id
    except psycopg2.IntegrityError:
        conn.rollback()
        return None
    finally:
        conn.close()

def get_user_by_email(email):
    """Fetch user row by email."""
    conn = get_db()
    with conn.cursor(cursor_factory=DictCursor) as cur:
        cur.execute("SELECT * FROM users WHERE email = %s", (email.lower().strip(),))
        row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def get_user_by_id(user_id):
    """Fetch user row by id."""
    conn = get_db()
    with conn.cursor(cursor_factory=DictCursor) as cur:
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def verify_user(user_id):
    """Mark a user as verified."""
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("UPDATE users SET is_verified = TRUE WHERE id = %s", (user_id,))
    conn.commit()
    conn.close()

def update_risk_profile(user_id, risk_profile):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("UPDATE users SET risk_profile = %s WHERE id = %s", (risk_profile.capitalize(), user_id))
    conn.commit()
    conn.close()

# ──────────────────────────────────────────────
# Robinhood connection queries
# ──────────────────────────────────────────────

def save_rh_connection(user_id, rh_email_enc, rh_pass_enc):
    """Upsert Robinhood credentials (encrypted) for a user."""
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO robinhood_connections (user_id, rh_email_enc, rh_pass_enc, connected_at, is_active)
            VALUES (%s, %s, %s, CURRENT_TIMESTAMP, 1)
            ON CONFLICT (user_id) DO UPDATE SET
                rh_email_enc = EXCLUDED.rh_email_enc,
                rh_pass_enc  = EXCLUDED.rh_pass_enc,
                connected_at = CURRENT_TIMESTAMP,
                is_active    = 1
        """, (user_id, rh_email_enc, rh_pass_enc))
    conn.commit()
    conn.close()

def get_rh_connection(user_id):
    """Fetch active RH connection for a user."""
    conn = get_db()
    with conn.cursor(cursor_factory=DictCursor) as cur:
        cur.execute(
            "SELECT * FROM robinhood_connections WHERE user_id = %s AND is_active = 1",
            (user_id,)
        )
        row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def delete_rh_connection(user_id):
    """Deactivate RH connection for a user."""
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE robinhood_connections SET is_active = 0 WHERE user_id = %s",
            (user_id,)
        )
    conn.commit()
    conn.close()

# ──────────────────────────────────────────────
# Subscription queries
# ──────────────────────────────────────────────

def get_subscription(user_id):
    """Fetch subscription for a user."""
    conn = get_db()
    with conn.cursor(cursor_factory=DictCursor) as cur:
        cur.execute("SELECT * FROM subscriptions WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def set_subscription(user_id, plan="premium", status="active", expires_at=None):
    """Create or update a subscription."""
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO subscriptions (user_id, plan, status, started_at, expires_at)
            VALUES (%s, %s, %s, CURRENT_TIMESTAMP, %s)
            ON CONFLICT (user_id) DO UPDATE SET
                plan       = EXCLUDED.plan,
                status     = EXCLUDED.status,
                expires_at = EXCLUDED.expires_at
        """, (user_id, plan, status, expires_at))
    conn.commit()
    conn.close()

# ──────────────────────────────────────────────
# AI usage queries
# ──────────────────────────────────────────────

def get_ai_usage_today(user_id):
    """Get number of AI calls used today."""
    from datetime import date
    today = date.today().isoformat()
    conn = get_db()
    with conn.cursor(cursor_factory=DictCursor) as cur:
        cur.execute(
            "SELECT count FROM ai_usage WHERE user_id = %s AND usage_date = %s",
            (user_id, today),
        )
        row = cur.fetchone()
    conn.close()
    return row["count"] if row else 0

def increment_ai_usage(user_id):
    """Increment AI usage counter for today."""
    from datetime import date
    today = date.today().isoformat()
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO ai_usage (user_id, usage_date, count)
            VALUES (%s, %s, 1)
            ON CONFLICT (user_id, usage_date) DO UPDATE SET count = ai_usage.count + 1
        """, (user_id, today))
    conn.commit()
    conn.close()
