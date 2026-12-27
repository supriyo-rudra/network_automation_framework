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
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate
from pathlib import Path


def send_report_email(
    html_body_path: Path = Path("reports/email_body.html"),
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
    mail_to_raw = (
        os.getenv("MAIL_TO", "").strip()
        or os.getenv("NOTIFY_EMAIL", "").strip()
        or smtp_user
    )
    recipients = [addr.strip() for addr in mail_to_raw.split(",") if addr.strip()]
    mail_from = os.getenv("MAIL_FROM", "").strip() or smtp_user
    prefix = os.getenv("MAIL_SUBJECT_PREFIX", "").strip() or "Network Automation Run"
    status = "Passed" if os.getenv("CI_JOB_STATUS", "").lower() == "success" else os.getenv("CI_JOB_STATUS", "Completed").title()
    branch = os.getenv("GITHUB_REF_NAME", "main")

    msg = MIMEMultipart("mixed")
    msg["From"] = formataddr(("Supriyo Rudra", mail_from))
    msg["To"] = ", ".join(recipients)
    msg["Date"] = formatdate(localtime=True)
    msg["Subject"] = f"{prefix} — {status} ({branch})"

    html_content = (
        html_body_path.read_text(encoding="utf-8")
        if html_body_path.exists()
        else f"<p>Hi Supriyo,<br/><br/>The latest Robot Framework run finished with status: <strong>{status}</strong>.<br/><br/>Regards,<br/>Supriyo Rudra</p>"
    )
    msg.attach(MIMEText(html_content, "html", "utf-8"))

    for file_path in attachments:
        if file_path.exists():
            part = MIMEApplication(file_path.read_bytes(), _subtype="html")
            part.add_header("Content-Disposition", "attachment", filename=file_path.name)
            msg.attach(part)

    print(f"Sending email report to {', '.join(recipients)} via {smtp_host}:{smtp_port} ...")
    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=30) as server:
            server.login(smtp_user, smtp_pass)
            server.sendmail(mail_from, recipients, msg.as_string())
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(mail_from, recipients, msg.as_string())

    print("Email sent successfully.")


if __name__ == "__main__":
    send_report_email()
