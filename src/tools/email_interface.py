import imaplib
import smtplib
import email
import os
import re
from email.mime.text import MIMEText
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class EmailInterface:
    def __init__(self):
        self.imap_server = "imap.gmail.com"
        self.smtp_server = "smtp.gmail.com"
        self.email_user = os.getenv("EMAIL_ACCOUNT")
        self.email_pass = os.getenv("EMAIL_PASSWORD")
        self.allowed_senders = os.getenv("ALLOWED_SENDERS", "").split(",")

    def fetch_unread(self):
        """Fetches unread emails from allowed senders only."""
        try:
            mail = imaplib.IMAP4_SSL(self.imap_server)
            mail.login(self.email_user, self.email_pass)
            mail.select("inbox")

            status, messages = mail.search(None, '(UNSEEN)')
            email_ids = messages[0].split()

            results = []
            
            for eid in email_ids:
                status, msg_data = mail.fetch(eid, "(RFC822)")
                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)
                
                from_addr = email.utils.parseaddr(msg.get("From"))[1].lower()
                
                if from_addr not in [s.lower() for s in self.allowed_senders]:
                    print(f"🔒 Ignoring email from {from_addr}")
                    continue

                subject = msg.get("Subject", "(No Subject)")
                body = self._extract_body(msg)
                
                # Mark as seen
                mail.store(eid, '+FLAGS', '\\Seen')
                
                results.append({
                    "from": from_addr,
                    "subject": subject,
                    "body": body
                })

            mail.logout()
            return results

        except Exception as e:
            print(f"❌ IMAP Error: {e}")
            return []

    def send_email(self, to_addr: str, body: str, subject: str = "Message from Amina"):
        """Sends an email."""
        try:
            msg = MIMEText(body)
            msg["Subject"] = subject
            msg["From"] = self.email_user
            msg["To"] = to_addr

            with smtplib.SMTP_SSL(self.smtp_server, 465) as server:
                server.login(self.email_user, self.email_pass)
                server.sendmail(self.email_user, [to_addr], msg.as_string())
            
            return True
        except Exception as e:
            print(f"❌ SMTP Error: {e}")
            return False

    def _extract_body(self, msg):
        """Helper to extract plain text body."""
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    return part.get_payload(decode=True).decode(errors="ignore").strip()
        else:
            return msg.get_payload(decode=True).decode(errors="ignore").strip()
        return ""