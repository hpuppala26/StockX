import smtplib
import os
from dotenv import load_dotenv

load_dotenv()
try:
    with smtplib.SMTP("smtp-relay.brevo.com", 587) as server:
        server.set_debuglevel(1)
        server.starttls()
        server.login(os.environ["SMTP_EMAIL"], os.environ["SMTP_PASSWORD"])
        msg = f"Subject: Test\n\nThis is a test from StockPulse."
        server.sendmail(os.environ["SMTP_EMAIL"], "hrithik.puppala@example.com", msg)
        print("Success")
except Exception as e:
    print("Error:", e)
