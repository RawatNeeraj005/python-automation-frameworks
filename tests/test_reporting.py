import email
import sqlite3
from datetime import date

import pandas as pd
import pytest
from openpyxl import load_workbook

from automation_common.synthetic import build_sales_sqlite
from reporting_automation.cli import run as run_report
from reporting_automation.email_sender import (DryRunEmailSender, SmtpEmailSender, build_message,
                                               sender_from_env)
from reporting_automation.kpis import SqlSource, build_kpi_pack
from reporting_automation.periods import report_periods
from reporting_automation.powerbi import PowerBIRefreshClient
from reporting_automation.render import render_email_html, render_excel


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return build_sales_sqlite(tmp_path_factory.mktemp("db") / "sales.db")


@pytest.mark.parametrize("freq,run_date,cur,prev", [
    ("daily", date(2026, 1, 1), ("2025-12-31", "2025-12-31"), ("2025-12-30", "2025-12-30")),
    ("weekly", date(2025, 12, 31), ("2025-12-22", "2025-12-28"), ("2025-12-15", "2025-12-21")),
    ("monthly", date(2026, 1, 15), ("2025-12-01", "2025-12-31"), ("2025-11-01", "2025-11-30")),
    ("monthly", date(2024, 3, 1), ("2024-02-01", "2024-02-29"), ("2024-01-01", "2024-01-31")),
])
def test_report_periods(freq, run_date, cur, prev):
    c, p = report_periods(freq, run_date)
    assert (str(c.start), str(c.end)) == cur
    assert (str(p.start), str(p.end)) == prev


def test_report_periods_rejects_unknown():
    with pytest.raises(ValueError):
        report_periods("hourly", date(2026, 1, 1))


def test_kpis_match_direct_sql(db):
    cur, prev = report_periods("monthly", date(2026, 1, 1))
    pack = build_kpi_pack(SqlSource(db), cur, prev)
    with sqlite3.connect(db) as con:
        rev, orders = con.execute("SELECT SUM(revenue), COUNT(DISTINCT order_id) FROM orders "
                                  "WHERE order_date BETWEEN '2025-12-01' AND '2025-12-31'").fetchone()
    h = pack.headline.set_index("kpi")
    assert h.loc["Revenue", "current"] == pytest.approx(rev)
    assert h.loc["Orders", "current"] == orders
    assert h.loc["Average order value", "current"] == pytest.approx(rev / orders)
    assert pack.by_region["share_pct"].sum() == pytest.approx(100)
    assert len(pack.daily) == 31


def test_empty_period_adds_note(db):
    cur, prev = report_periods("monthly", date(2030, 6, 1))
    pack = build_kpi_pack(SqlSource(db), cur, prev)
    assert pack.notes and "No orders" in pack.notes[0]


def test_excel_and_html_render(db, tmp_path):
    cur, prev = report_periods("weekly", date(2025, 12, 31))
    pack = build_kpi_pack(SqlSource(db), cur, prev)
    xlsx = render_excel(pack, tmp_path / "r.xlsx")
    wb = load_workbook(xlsx)
    assert wb.sheetnames == ["Summary", "By region", "Top products", "Daily trend"]
    assert wb["Summary"]["A5"].value == "Revenue"
    assert len(wb["Daily trend"]._charts) == 1
    html = render_email_html(pack)
    assert "Sales KPI report" in html and "<style" not in html   # inline styles only


def test_dry_run_sender_writes_eml_with_attachment(tmp_path):
    att = tmp_path / "a.xlsx"
    att.write_bytes(b"fake")
    msg = build_message("from@example.com", ["to@example.com"], "Weekly KPI 2025-W52", "<p>hi</p>", [att])
    result = DryRunEmailSender(tmp_path / "outbox").send(msg)
    assert result.startswith("DRY RUN")
    eml = next((tmp_path / "outbox").glob("*.eml"))
    parsed = email.message_from_bytes(eml.read_bytes())
    assert [p.get_filename() for p in parsed.walk() if p.get_filename()] == ["a.xlsx"]


def test_sender_from_env_defaults_to_dry_run(tmp_path):
    assert isinstance(sender_from_env(tmp_path, env={}), DryRunEmailSender)


def test_smtp_mode_requires_env_and_hides_password(tmp_path):
    with pytest.raises(RuntimeError, match="SMTP_HOST"):
        sender_from_env(tmp_path, env={"REPORT_EMAIL_MODE": "smtp"})
    s = SmtpEmailSender(env={"SMTP_HOST": "smtp.example.com", "SMTP_USER": "u", "SMTP_PASSWORD": "s3cret"})
    assert "s3cret" not in repr(s)


def test_powerbi_stub_never_calls_network():
    client = PowerBIRefreshClient(env={"PBI_WORKSPACE_ID": "ws", "PBI_DATASET_ID": "ds"})
    req = client.trigger_refresh()
    assert req.url.endswith("/groups/ws/datasets/ds/refreshes") and req.method == "POST"
    with pytest.raises(NotImplementedError):
        client.trigger_refresh(dry_run=False)


def test_end_to_end_run(db, tmp_path, monkeypatch):
    monkeypatch.delenv("REPORT_EMAIL_MODE", raising=False)
    res = run_report("monthly", date(2026, 1, 1), db, tmp_path, ["x@example.com"], refresh_powerbi=True)
    assert res["xlsx"].exists()
    assert any(l.startswith("DRY RUN") for l in res["log"])
    assert any("Power BI refresh (stub" in l for l in res["log"])
    assert pd.Timestamp(res["period"].start) == pd.Timestamp("2025-12-01")
