"""
StockPulse — Email Service
Sends OTP and notification emails via SMTP.
"""

import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import config

log = logging.getLogger(__name__)


def send_otp_email(to_email, otp_code, user_name=""):
    """Send OTP verification email."""
    smtp_host = getattr(config, "SMTP_HOST", "")
    smtp_port = getattr(config, "SMTP_PORT", 587)
    smtp_email = getattr(config, "SMTP_EMAIL", "")
    smtp_password = getattr(config, "SMTP_PASSWORD", "")

    if not smtp_host or not smtp_email or not smtp_password:
        log.warning("SMTP not configured — OTP will only be logged to console")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = f"StockPulse <{smtp_email}>"
        msg["To"] = to_email
        msg["Subject"] = f"Your StockPulse verification code: {otp_code}"

        greeting = f"Hi {user_name}," if user_name else "Hi,"

        html = f"""
        <div style="background-color:#0b0d17; color:#f1f5f9; font-family:'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; padding:40px 20px; text-align:center;">
          <div style="max-width:500px; margin:0 auto; background:linear-gradient(180deg, rgba(30,41,59,0.5) 0%, rgba(15,23,42,0.8) 100%); border:1px solid #334155; border-radius:16px; padding:40px 30px; box-shadow:0 10px 40px -10px rgba(0,0,0,0.5);">
            
            <div style="margin-bottom:30px;">
              <span style="font-size:24px; font-weight:800; letter-spacing:-0.5px;">
                <span style="display:inline-block; width:12px; height:12px; background-color:#34d399; border-radius:50%; margin-right:8px; box-shadow:0 0 10px rgba(52,211,153,0.5);"></span>
                Stock<span style="color:#34d399;">Pulse</span>
              </span>
            </div>

            <h2 style="font-size:20px; font-weight:600; color:#f1f5f9; margin-bottom:15px; text-align:left;">{greeting}</h2>
            <p style="font-size:15px; color:#cbd5e1; line-height:1.6; text-align:left; margin-bottom:30px;">
              Welcome to the future of portfolio analysis. Please use the verification code below to confirm your account and access Wall Street-grade AI insights.
            </p>

            <div style="background-color:#0f172a; border:1px solid #1e293b; border-radius:12px; padding:20px; margin-bottom:30px;">
              <div style="font-size:12px; text-transform:uppercase; letter-spacing:1px; color:#94a3b8; margin-bottom:10px;">Verification Code</div>
              <div style="font-size:36px; font-weight:800; letter-spacing:8px; color:#34d399; font-family:monospace;">
                {otp_code}
              </div>
            </div>

            <p style="font-size:13px; color:#64748b; line-height:1.5;">
              This code expires in 5 minutes.<br/>
              If you didn't request this code, you can safely ignore this email.
            </p>

          </div>
          
          <div style="margin-top:30px; font-size:12px; color:#475569;">
            <p>© 2026 StockPulse. All rights reserved.</p>
            <p>San Francisco, CA</p>
          </div>
        </div>
        """

        msg.attach(MIMEText(html, "html"))

        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(smtp_email, smtp_password)
            server.sendmail(smtp_email, to_email, msg.as_string())

        log.info("OTP email sent to %s", to_email)
        return True

    except Exception as e:
        log.error("Failed to send OTP email: %s", e)
        return False
