"""Pluggable alert notifiers: console and Microsoft Teams incoming webhook (stub).

The Teams webhook URL is a secret (anyone holding it can post to the channel),
so it is read only from the TEAMS_WEBHOOK_URL environment variable. The Teams
notifier defaults to dry_run=True and has not been exercised against a real
channel in this repo; the HTTP transport is injectable so tests never touch the
network.
"""
from __future__ import annotations

import json
import os
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable


@dataclass
class Alert:
    kpi: str
    date: str
    value: float
    expected: float | None
    lower: float | None
    upper: float | None
    method: str
    severity: str = "warning"

    @property
    def direction(self) -> str:
        if self.expected is None:
            return "outside threshold"
        return "above" if self.value > self.expected else "below"

    @property
    def deviation_pct(self) -> float | None:
        if not self.expected:
            return None
        return 100.0 * (self.value - self.expected) / self.expected

    def text(self) -> str:
        dev = "" if self.deviation_pct is None else f" ({self.deviation_pct:+.1f}% vs expected {self.expected:,.2f})"
        return (f"[{self.severity.upper()}] {self.kpi} on {self.date}: {self.value:,.2f} is {self.direction} "
                f"the expected range [{self.lower:,.2f}, {self.upper:,.2f}]{dev} - method {self.method}")


class Notifier(ABC):
    @abstractmethod
    def notify(self, alerts: list[Alert]) -> None: ...


class ConsoleNotifier(Notifier):
    def __init__(self, printer: Callable[[str], None] = print):
        self.printer = printer

    def notify(self, alerts: list[Alert]) -> None:
        for a in alerts:
            self.printer(a.text())


class TeamsWebhookNotifier(Notifier):
    def __init__(self, dry_run: bool = True, env: dict[str, str] | None = None,
                 transport: Callable[[str, bytes], int] | None = None):
        env = dict(os.environ if env is None else env)
        self.url = env.get("TEAMS_WEBHOOK_URL")
        self.dry_run = dry_run
        self.transport = transport or self._post
        self.sent_payloads: list[dict] = []

    @staticmethod
    def _post(url: str, body: bytes) -> int:  # pragma: no cover - real network call
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status

    @staticmethod
    def build_payload(alerts: list[Alert]) -> dict:
        """Adaptive Card wrapped in the message envelope accepted by Teams webhooks."""
        facts = [{"title": f"{a.kpi} {a.date}", "value": a.text()} for a in alerts]
        return {
            "type": "message",
            "attachments": [{
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard",
                    "version": "1.4",
                    "body": [
                        {"type": "TextBlock", "size": "Medium", "weight": "Bolder",
                         "text": f"KPI monitor: {len(alerts)} anomaly alert(s)"},
                        {"type": "FactSet", "facts": facts},
                    ],
                },
            }],
        }

    def notify(self, alerts: list[Alert]) -> None:
        if not alerts:
            return
        payload = self.build_payload(alerts)
        self.sent_payloads.append(payload)
        if self.dry_run:
            return
        if not self.url:
            raise RuntimeError("TEAMS_WEBHOOK_URL is not set; cannot send (use dry_run=True to test)")
        status = self.transport(self.url, json.dumps(payload).encode("utf-8"))
        if status >= 300:
            raise RuntimeError(f"Teams webhook returned HTTP {status}")
