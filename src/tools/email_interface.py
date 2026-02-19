import imaplib
import smtplib
import email
import os
import logging
from email.mime.text import MIMEText
from email.header import decode_header
from dotenv import load_dotenv

load_dotenv()

# Logger configuration
logger = logging.getLogger("Amina.Email")

class EmailInterface:
    def __init__(self):
        # Load from .env
        self.email_address = os.getenv("EMAIL_ADDRESS")
        self.email_password = os.getenv("EMAIL_PASSWORD")
        
        # --- OUTLOOK CONFIGURATION ---
        self.imap_server = "outlook.office365.com"
        self.smtp_server = "smtp.office365.com"
        self.smtp_port = 587
        
        # Validation
        if not self.email_address or not self.email_password:
            logger.warning("Email credentials missing in .env")
        
        # Parse and clean the whitelist
        raw_allowed = os.getenv("ALLOWED_SENDERS", "")
        self.allowed_senders = [s.strip().lower() for s in raw_allowed.split(",") if s.strip()]
        
        if not self.allowed_senders:
            logger.warning("⚠️ No ALLOWED_SENDERS defined! Email capabilities are effectively disabled.")

    def _is_allowed(self, email_addr: str) -> bool:
        """Helper to enforce the firewall."""
        if not email_addr: return False
        return email_addr.strip().lower() in self.allowed_senders

    def fetch_unread(self, limit=3):
        """Fetches unread emails ONLY from the whitelist."""
        try:
            mail = imaplib.IMAP4_SSL(self.imap_server)
            mail.login(self.email_address, self.email_password)
            mail.select("inbox")

            status, messages = mail.search(None, '(UNSEEN)')
            if status != "OK" or not messages[0]:
                return []

            email_ids = messages[0].split()[-limit:]
            results = []
            
            for eid in email_ids:
                _, msg_data = mail.fetch(eid, "(RFC822)")
                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)
                
                # Robust extraction of sender email
                from_header = msg.get("From")
                from_addr = email.utils.parseaddr(from_header)[1].lower()
                
                # 1. INCOMING FIREWALL
                if not self._is_allowed(from_addr):
                    logger.info(f"🛡️ Ignored incoming email from unauthorized: {from_addr}")
                    continue

                subject, encoding = decode_header(msg.get("Subject", "(No Subject)"))[0]
                if isinstance(subject, bytes):
                    subject = subject.decode(encoding if encoding else "utf-8")
                
                body = self._extract_body(msg)
                
                # Mark as seen only if we processed it
                mail.store(eid, '+FLAGS', '\\Seen')
                
                results.append({
                    "from": from_addr,
                    "subject": subject,
                    "body": body[:500] + "..." if len(body) > 500 else body
                })

            mail.logout()
            return results

        except Exception as e:
            logger.error(f"IMAP Error: {e}")
            return []

    def send_email(self, to_addr: str, body: str, subject: str = "Message from Amina") -> str:
        """Sends an email ONLY if the recipient is in the whitelist."""
        
        # 2. OUTGOING FIREWALL (This was missing)
        if not self._is_allowed(to_addr):
            logger.warning(f"⛔ SECURITY BLOCK: Attempted to email '{to_addr}' (Not in ALLOWED_SENDERS).")
            return f"Security Violation: I cannot email {to_addr}. They are not in your allowed contacts."

        try:
            msg = MIMEText(body)
            msg["Subject"] = subject
            msg["From"] = self.email_address
            msg["To"] = to_addr

            with smtplib.SMTP_SSL(self.smtp_server, 465) as server:
                server.login(self.email_address, self.email_password)
                server.sendmail(self.email_address, [to_addr], msg.as_string())
            
            logger.info(f"📧 Sent email to {to_addr}")
            return f"Email sent to {to_addr}."
        except Exception as e:
            logger.error(f"SMTP Error: {e}")
            return f"Failed to send email: {e}"

    def _extract_body(self, msg):
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    return part.get_payload(decode=True).decode(errors="ignore").strip()
        else:
            return msg.get_payload(decode=True).decode(errors="ignore").strip()
        return ""