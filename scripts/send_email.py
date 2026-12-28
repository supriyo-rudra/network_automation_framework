"""Send Robot Framework HTML report via SMTP (plain HTML attachments, no zip).

Author: Supriyo Rudra

Environment variables:
  - SMTP_HOST (optional, default: smtp.gmail.com)
  - SMTP_PORT (optional, default: 465)
  - SMTP_USERNAME (required)
  - SMTP_PASSWORD (required)
  - MAIL_TO or NOTIFY_EMAIL (optional, defaults to SMTP_USERNAME)
  - MAIL_FROM (optional, defaults to SMTP_USERNAME)
  - MAIL_SUBJECT_PREFIX (optional, default: Network Automation Run)
"""

from __future__ import annotations

import os
import smtplib
import time
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate
from pathlib import Path

MAX_TOTAL_ATTACHMENT_BYTES = 20 * 1024 * 1024  # Safe buffer below Gmail's 25 MB limit
MAX_SEND_ATTEMPTS = 3


def _dedupe_recipients(raw: str) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for addr in raw.split(","):
        cleaned = addr.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            result.append(cleaned)
    return result


def _status_label(raw_status: str) -> str:
    return {
        "success": "Passed",
        "failure": "Failed",
        "cancelled": "Cancelled",
        "skipped": "Skipped",
    }.get(raw_status.strip().lower(), raw_status.strip().title() or "Completed")


def _send_via_smtp(smtp_host: str, smtp_port: int, smtp_user: str, smtp_pass: str, mail_from: str, recipients: list[str], payload: str) -> None:
    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=30) as server:
            server.login(smtp_user, smtp_pass)
            server.sendmail(mail_from, recipients, payload)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(mail_from, recipients, payload)


def send_report_email(
    html_body_path: Path = Path("reports/email_body.html"),
    subject_path: Path = Path("reports/email_subject.txt"),
    attachments: tuple[Path, ...] = (
        Path("reports/robot/report.html"),
        Path("reports/robot/log.html"),
    ),
) -> None:
    smtp_user = os.getenv("SMTP_USERNAME", "").strip()
    smtp_pass = os.getenv("SMTP_PASSWORD", "").strip()
    if not smtp_user or not smtp_pass:
        print(
            "::notice::Email skipped because SMTP_USERNAME / SMTP_PASSWORD secrets "
            "are not configured in Settings > Secrets and variables > Actions."
        )
        return

    smtp_host = os.getenv("SMTP_HOST", "").strip() or "smtp.gmail.com"
    smtp_port = int(os.getenv("SMTP_PORT", "").strip() or "465")
    mail_to_raw = os.getenv("MAIL_TO", "").strip() or os.getenv("NOTIFY_EMAIL", "").strip() or smtp_user
    recipients = _dedupe_recipients(mail_to_raw)
    if not recipients:
        raise ValueError("No valid recipient email addresses found in MAIL_TO / NOTIFY_EMAIL / SMTP_USERNAME.")

    mail_from = os.getenv("MAIL_FROM", "").strip() or smtp_user
    prefix = os.getenv("MAIL_SUBJECT_PREFIX", "").strip() or "Network Automation Run"
    status = _status_label(os.getenv("CI_JOB_STATUS", ""))
    branch = os.getenv("GITHUB_REF_NAME", "main")

    subject = (
        subject_path.read_text(encoding="utf-8").strip()
        if subject_path.exists()
        else f"{prefix} — {status} ({branch})"
    )

    msg = MIMEMultipart("mixed")
    msg["From"] = formataddr(("Supriyo Rudra", mail_from))
    msg["To"] = ", ".join(recipients)
    msg["Date"] = formatdate(localtime=True)
    msg["Subject"] = subject

    html_content = (
        html_body_path.read_text(encoding="utf-8")
        if html_body_path.exists()
        else (
            f"<p>Hi Supriyo,<br/><br/>The latest Robot Framework run on <strong>{branch}</strong> "
            f"finished with status: <strong>{status}</strong>.<br/><br/>Regards,<br/>Supriyo Rudra</p>"
        )
    )
    msg.attach(MIMEText(html_content, "html", "utf-8"))

    attached_bytes = 0
    for file_path in attachments:
        if not file_path.exists():
            print(f"Skipping missing attachment: {file_path}")
            continue
        size = file_path.stat().st_size
        if attached_bytes + size > MAX_TOTAL_ATTACHMENT_BYTES:
            print(f"Warning: Skipping {file_path.name} ({size} bytes) to stay under Gmail size limit.")
            continue
        part = MIMEApplication(file_path.read_bytes(), _subtype="html")
        part.add_header("Content-Disposition", "attachment", filename=file_path.name)
        msg.attach(part)
        attached_bytes += size

    payload = msg.as_string()
    print(f"Sending '{subject}' to {', '.join(recipients)} via {smtp_host}:{smtp_port} ...")

    for attempt in range(1, MAX_SEND_ATTEMPTS + 1):
        try:
            _send_via_smtp(smtp_host, smtp_port, smtp_user, smtp_pass, mail_from, recipients, payload)
            print("Email sent successfully.")
            return
        except smtplib.SMTPAuthenticationError:
            # Never retry bad credentials
            raise
        except (smtplib.SMTPException, TimeoutError, OSError) as exc:
            if attempt == MAX_SEND_ATTEMPTS:
                raise
            wait_s = attempt * 5
            print(f"Transient SMTP error on attempt {attempt}/{MAX_SEND_ATTEMPTS}: {exc}. Retrying in {wait_s}s ...")
            time.sleep(wait_s)


if __name__ == "__main__":
    send_report_email()
