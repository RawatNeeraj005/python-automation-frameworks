"""Email delivery behind an interface, dry-run by default.

No credentials live in code or config files. SmtpEmailSender reads everything
from environment variables (populate them from a secret store such as Azure Key
Vault or AWS Parameter Store in the scheduler, never commit them).

    REPORT_EMAIL_MODE   dry_run (default) | smtp
    SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASSWORD, SMTP_FROM
"""
from __future__ import annotations

import os
import smtplib
from abc import ABC, abstractmethod
from email.message import EmailMessage
from pathlib import Path


def build_message(sender: str, recipients: list[str], subject: str, html_body: str,
                  attachments: list[Path] | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = subject
    msg.set_content("This report is best viewed in an HTML-capable email client.")
    msg.add_alternative(html_body, subtype="html")
    for p in attachments or []:
        p = Path(p)
        subtype = "vnd.openxmlformats-officedocument.spreadsheetml.sheet" if p.suffix == ".xlsx" else "octet-stream"
        msg.add_attachment(p.read_bytes(), maintype="application", subtype=subtype, filename=p.name)
    return msg


class EmailSender(ABC):
    @abstractmethod
    def send(self, msg: EmailMessage) -> str:
        """Deliver the message and return a short description of what happened."""


class DryRunEmailSender(EmailSender):
    """Writes the message to an outbox folder as .eml instead of sending it."""

    def __init__(self, outbox: str | Path):
        self.outbox = Path(outbox)

    def send(self, msg: EmailMessage) -> str:
        self.outbox.mkdir(parents=True, exist_ok=True)
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in msg["Subject"])[:80]
        path = self.outbox / f"{safe}.eml"
        path.write_bytes(bytes(msg))
        return f"DRY RUN: message to {msg['To']} written to {path}"


class SmtpEmailSender(EmailSender):
    """Sends through SMTP with STARTTLS. Not exercised against a real server in this repo."""

    def __init__(self, env: dict[str, str] | None = None):
        env = dict(os.environ if env is None else env)
        missing = [k for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD") if not env.get(k)]
        if missing:
            raise RuntimeError(f"SMTP mode needs environment variables: {', '.join(missing)}")
        self.host = env["SMTP_HOST"]
        self.port = int(env.get("SMTP_PORT", "587"))
        self.user = env["SMTP_USER"]
        self._password = env["SMTP_PASSWORD"]

    def __repr__(self) -> str:  # never leak the password in logs
        return f"SmtpEmailSender(host={self.host!r}, port={self.port}, user={self.user!r})"

    def send(self, msg: EmailMessage) -> str:  # pragma: no cover - needs a real server
        with smtplib.SMTP(self.host, self.port, timeout=30) as s:
            s.starttls()
            s.login(self.user, self._password)
            s.send_message(msg)
        return f"SENT via {self.host}:{self.port} to {msg['To']}"


def sender_from_env(outbox: str | Path, env: dict[str, str] | None = None) -> EmailSender:
    env = dict(os.environ if env is None else env)
    mode = env.get("REPORT_EMAIL_MODE", "dry_run").lower()
    if mode == "smtp":
        return SmtpEmailSender(env)
    if mode != "dry_run":
        raise ValueError(f"REPORT_EMAIL_MODE must be dry_run or smtp, got '{mode}'")
    return DryRunEmailSender(outbox)
