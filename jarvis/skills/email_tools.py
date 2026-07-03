"""
Email tools — read, search, and send emails via IMAP/SMTP.

Free — uses your existing email account credentials.
Gmail: requires an App Password (not your regular password).
Outlook/Hotmail: uses regular credentials.
"""

import email
import imaplib
import smtplib
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pathlib import Path
from typing import Optional


def _get_email_credentials() -> dict:
    """Get email credentials from environment variables."""
    return {
        "email": os.getenv("JARVIS_EMAIL", ""),
        "password": os.getenv("JARVIS_EMAIL_PASSWORD", ""),
        "imap_server": os.getenv("JARVIS_IMAP_SERVER", ""),
        "smtp_server": os.getenv("JARVIS_SMTP_SERVER", ""),
        "smtp_port": int(os.getenv("JARVIS_SMTP_PORT", "587")),
    }


def _auto_detect_provider(email_addr: str) -> dict:
    """Auto-detect IMAP/SMTP settings for common providers."""
    domain = email_addr.lower().split("@")[-1] if "@" in email_addr else ""

    providers = {
        "gmail.com": {
            "imap_server": "imap.gmail.com",
            "smtp_server": "smtp.gmail.com",
            "smtp_port": 587,
        },
        "outlook.com": {
            "imap_server": "outlook.office365.com",
            "smtp_server": "smtp.office365.com",
            "smtp_port": 587,
        },
        "hotmail.com": {
            "imap_server": "outlook.office365.com",
            "smtp_server": "smtp.office365.com",
            "smtp_port": 587,
        },
        "yahoo.com": {
            "imap_server": "imap.mail.yahoo.com",
            "smtp_server": "smtp.mail.yahoo.com",
            "smtp_port": 587,
        },
        "proton.me": {
            "imap_server": "127.0.0.1",  # Requires Proton Bridge
            "smtp_server": "127.0.0.1",
            "smtp_port": 1025,
        },
    }
    return providers.get(domain, {})


# =============================================================================
# EMAIL READING
# =============================================================================

def read_emails(
    folder: str = "INBOX",
    limit: int = 10,
    unread_only: bool = False,
    search_term: Optional[str] = None,
) -> str:
    """Read recent emails from your inbox via IMAP.

    Requires JARVIS_EMAIL and JARVIS_EMAIL_PASSWORD environment variables.
    For Gmail, use an App Password (not your regular password).

    Args:
        folder: Mail folder (default: INBOX)
        limit: Maximum emails to return (default 10)
        unread_only: Only show unread emails (default False)
        search_term: Optional search like 'from:boss@company.com' or 'subject:meeting'

    Returns:
        Formatted list of emails with from, subject, date, and body preview.
    """
    creds = _get_email_credentials()
    if not creds["email"] or not creds["password"]:
        return (
            "Error: Email not configured.\n\n"
            "Set these environment variables:\n"
            "  JARVIS_EMAIL=your@email.com\n"
            "  JARVIS_EMAIL_PASSWORD=your-app-password\n"
            "  JARVIS_IMAP_SERVER=imap.your-provider.com  (optional, auto-detected)\n\n"
            "For Gmail: create an App Password at https://myaccount.google.com/apppasswords"
        )

    provider = _auto_detect_provider(creds["email"])
    imap_server = creds["imap_server"] or provider.get("imap_server", "")
    if not imap_server:
        return "Error: Could not determine IMAP server. Set JARVIS_IMAP_SERVER."

    try:
        mail = imaplib.IMAP4_SSL(imap_server)
        mail.login(creds["email"], creds["password"])
        mail.select(folder)

        # Build search criteria
        criteria = []
        if unread_only:
            criteria.append("UNSEEN")
        if search_term:
            criteria.append(search_term)
        if not criteria:
            criteria.append("ALL")

        search_str = " ".join(criteria)
        status, messages = mail.search(None, search_str)

        if status != "OK":
            mail.logout()
            return f"Error searching emails: {status}"

        msg_ids = messages[0].split()
        if not msg_ids:
            return f"No emails found in {folder}" + (" (unread)" if unread_only else "")

        # Get most recent (last N)
        msg_ids = msg_ids[-limit:]

        lines = [f"Emails in {folder} ({len(msg_ids)} shown):", "=" * 50, ""]

        for msg_id in reversed(msg_ids):
            status, msg_data = mail.fetch(msg_id, "(RFC822)")
            if status != "OK":
                continue

            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)

            subject = msg.get("Subject", "(no subject)")
            sender = msg.get("From", "(unknown)")
            date = msg.get("Date", "")

            # Decode subject if needed
            decoded_parts = email.header.decode_header(subject)
            subject = "".join(
                part.decode(charset or "utf-8") if isinstance(part, bytes) else str(part)
                for part, charset in decoded_parts
            )

            # Get body preview
            body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    content_type = part.get_content_type()
                    if content_type == "text/plain":
                        try:
                            body = part.get_payload(decode=True).decode("utf-8", errors="replace")
                        except Exception:
                            body = str(part.get_payload())
                        break
            else:
                try:
                    body = msg.get_payload(decode=True).decode("utf-8", errors="replace")
                except Exception:
                    body = str(msg.get_payload())

            body_preview = body[:300].replace("\r", "").strip()
            if len(body) > 300:
                body_preview += "..."

            lines.append(f"From: {sender}")
            lines.append(f"Subject: {subject}")
            lines.append(f"Date: {date}")
            lines.append(f"---")
            lines.append(body_preview)
            lines.append("")
            lines.append("=" * 50)
            lines.append("")

        mail.logout()
        return "\n".join(lines)

    except imaplib.IMAP4.error as e:
        return f"IMAP error: {e}\nFor Gmail: make sure you're using an App Password and IMAP is enabled in Gmail settings."
    except Exception as e:
        return f"Error reading emails: {e}"


# =============================================================================
# EMAIL SENDING
# =============================================================================

def send_email(
    to: str,
    subject: str,
    body: str,
    cc: Optional[str] = None,
    bcc: Optional[str] = None,
) -> str:
    """Send an email via SMTP.

    Requires JARVIS_EMAIL and JARVIS_EMAIL_PASSWORD environment variables.

    Args:
        to: Recipient email address
        subject: Email subject line
        body: Email body text (plain text)
        cc: CC recipient (optional)
        bcc: BCC recipient (optional)

    Returns:
        Confirmation or error.
    """
    if not to or not subject or not body:
        return "Error: 'to', 'subject', and 'body' are all required."

    creds = _get_email_credentials()
    if not creds["email"] or not creds["password"]:
        return (
            "Error: Email not configured.\n"
            "Set JARVIS_EMAIL and JARVIS_EMAIL_PASSWORD environment variables."
        )

    provider = _auto_detect_provider(creds["email"])
    smtp_server = creds["smtp_server"] or provider.get("smtp_server", "")
    smtp_port = creds["smtp_port"] or provider.get("smtp_port", 587)

    if not smtp_server:
        return "Error: Could not determine SMTP server. Set JARVIS_SMTP_SERVER."

    try:
        msg = MIMEMultipart()
        msg["From"] = creds["email"]
        msg["To"] = to
        msg["Subject"] = subject
        if cc:
            msg["Cc"] = cc
        if bcc:
            msg["Bcc"] = bcc

        msg.attach(MIMEText(body, "plain", "utf-8"))

        # Connect and send
        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()
        server.login(creds["email"], creds["password"])

        all_recipients = [to]
        if cc:
            all_recipients.append(cc)
        if bcc:
            all_recipients.append(bcc)

        server.sendmail(creds["email"], all_recipients, msg.as_string())
        server.quit()

        return f"Email sent to {to}" + (f" (CC: {cc})" if cc else "")

    except smtplib.SMTPAuthenticationError:
        return "SMTP authentication failed. Check your email/password. For Gmail, use an App Password."
    except Exception as e:
        return f"Error sending email: {e}"


# =============================================================================
# EMAIL SEARCH
# =============================================================================

def search_emails(query: str, folder: str = "INBOX", limit: int = 10) -> str:
    """Search emails by keyword, sender, or subject.

    Args:
        query: Search term — looks in subject and sender
        folder: Mail folder (default: INBOX)
        limit: Maximum results (default 10)

    Returns:
        Matching emails with previews.
    """
    # Use IMAP search: look in subject and from fields
    search_criteria = f'OR SUBJECT "{query}" FROM "{query}"'
    return read_emails(folder=folder, limit=limit, search_term=search_criteria)


# =============================================================================
# EMAIL STATUS
# =============================================================================

def get_email_status() -> str:
    """Check email configuration status and inbox count.

    Returns:
        Configuration status and unread count.
    """
    creds = _get_email_credentials()

    if not creds["email"]:
        return (
            "Email not configured.\n\n"
            "Set these env vars to enable:\n"
            "  JARVIS_EMAIL=your@email.com\n"
            "  JARVIS_EMAIL_PASSWORD=your-app-password\n"
            "  JARVIS_IMAP_SERVER=imap.your-provider.com  (optional)\n"
            "  JARVIS_SMTP_SERVER=smtp.your-provider.com  (optional)"
        )

    provider = _auto_detect_provider(creds["email"])
    imap_server = creds["imap_server"] or provider.get("imap_server", "")

    if not imap_server:
        return f"Email configured for {creds['email']} but IMAP server unknown. Set JARVIS_IMAP_SERVER."

    try:
        mail = imaplib.IMAP4_SSL(imap_server)
        mail.login(creds["email"], creds["password"])
        mail.select("INBOX")
        status, messages = mail.search(None, "UNSEEN")
        unread = len(messages[0].split()) if messages[0] else 0
        status_all, all_msgs = mail.search(None, "ALL")
        total = len(all_msgs[0].split()) if all_msgs[0] else 0
        mail.logout()

        return (
            f"Email: {creds['email']}\n"
            f"Provider: {provider.get('imap_server', 'custom')}\n"
            f"Inbox: {unread} unread / {total} total\n"
            f"Status: Connected and working"
        )
    except Exception as e:
        return f"Email configured ({creds['email']}) but connection failed: {e}"
