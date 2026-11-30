import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from automation_common.synthetic import make_kpi_series
from kpi_monitoring.detectors import IQRDetector, RollingZScore, SeasonalBaseline, StaticThreshold, make_detector
from kpi_monitoring.monitor import KpiMonitor, load_config
from kpi_monitoring.notifiers import Alert, ConsoleNotifier, TeamsWebhookNotifier
from kpi_monitoring.state import StateStore

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "examples" / "kpi_monitoring" / "monitor.yaml"
INJECTED = ["2025-03-14", "2025-07-04", "2025-10-20"]


@pytest.fixture(scope="module")
def series():
    return make_kpi_series().set_index("date")


def flagged(det):
    return set(det.index[det["is_anomaly"]].strftime("%Y-%m-%d"))


@pytest.mark.parametrize("detector", [RollingZScore(28, 3.0), IQRDetector(28, 2.0), SeasonalBaseline(7, 6, 3.5)])
def test_detectors_find_all_injected_anomalies(series, detector):
    found = flagged(detector.detect(series["revenue"]))
    assert set(INJECTED) <= found


@pytest.mark.parametrize("day", ["2025-05-10", "2025-08-16", "2025-11-08"])
def test_seasonal_baseline_catches_moderate_weekend_drop_that_zscore_misses(day):
    # A 25% drop on a (normally strong) Saturday looks like an average weekday to a plain
    # rolling z-score, whose band is widened by the weekly pattern.
    s = make_kpi_series(anomalies={day: 0.75}).set_index("date")["revenue"]
    assert not RollingZScore(28, 3.0).detect(s).loc[day, "is_anomaly"]
    assert SeasonalBaseline(7, 6, 3.5).detect(s).loc[day, "is_anomaly"]


def test_baseline_uses_only_past_data():
    s = pd.Series([100.0] * 30 + [1000.0], index=pd.date_range("2025-01-01", periods=31))
    det = RollingZScore(window=10, threshold=3).detect(s.where(s.index < s.index[-1], 100.0) + 0)  # flat
    assert not det["is_anomaly"].any()
    noisy = s + np.tile([0.0, 1.0], 16)[:31]
    det2 = RollingZScore(window=10, threshold=3).detect(noisy)
    assert det2["is_anomaly"].iloc[-1]                          # spike judged against prior window
    assert det2["expected"].iloc[-1] == pytest.approx(noisy.iloc[-11:-1].mean())


def test_no_alerts_without_enough_history():
    s = pd.Series([1.0, 50.0, 1.0], index=pd.date_range("2025-01-01", periods=3))
    assert not RollingZScore(28).detect(s)["is_anomaly"].any()


def test_static_threshold():
    s = pd.Series([0.01, 0.03, 0.07], index=pd.date_range("2025-01-01", periods=3))
    det = StaticThreshold(0.02, 0.06).detect(s)
    assert det["is_anomaly"].tolist() == [True, False, True]


def test_make_detector_rejects_unknown():
    with pytest.raises(ValueError):
        make_detector({"method": "prophet"})


def test_monitor_alerts_once_and_persists_state(tmp_path):
    data = make_kpi_series()
    cfg = load_config(CONFIG)
    lines = []
    state_path = tmp_path / "state.json"
    m = KpiMonitor(cfg, [ConsoleNotifier(lines.append)], StateStore(state_path))
    res = m.run(data, now=pd.Timestamp("2026-01-01"), lookback_days=10_000)
    revenue_dates = {a.date for a in res.new_alerts if a.kpi == "revenue"}
    assert set(INJECTED) <= revenue_dates
    assert len(lines) == len(res.new_alerts)
    saved = json.loads(state_path.read_text())
    assert saved["kpis"]["revenue"]["last_evaluated_date"] == "2025-12-31"
    # second run with the same data: nothing new
    again = KpiMonitor(cfg, [ConsoleNotifier(lines.append)], StateStore(state_path)).run(
        data, now=pd.Timestamp("2026-01-01"), lookback_days=10_000)
    assert again.new_alerts == []


def test_incremental_run_only_alerts_on_new_dates(tmp_path):
    cfg = {"kpis": [{"name": "revenue", "detector": {"method": "seasonal_baseline", "weeks": 6}}]}
    full = make_kpi_series(anomalies={"2025-07-04": 1.8, "2025-12-31": 0.4})
    state = tmp_path / "s.json"
    KpiMonitor(cfg, [], StateStore(state)).run(full[full["date"] <= "2025-12-30"], lookback_days=10_000)
    res = KpiMonitor(cfg, [], StateStore(state)).run(full)
    assert [a.date for a in res.new_alerts] == ["2025-12-31"]


def test_first_run_default_lookback_is_one_day(tmp_path):
    cfg = load_config(CONFIG)
    res = KpiMonitor(cfg, [], StateStore(tmp_path / "s.json")).run(make_kpi_series())
    assert all(a.date == "2025-12-31" for a in res.new_alerts)


def test_teams_notifier_dry_run_and_injected_transport():
    alert = Alert("revenue", "2025-07-04", 38000.0, 22000.0, 18000.0, 25000.0, "seasonal_baseline", "critical")
    dry = TeamsWebhookNotifier(dry_run=True, env={})
    dry.notify([alert])
    card = dry.sent_payloads[0]["attachments"][0]["content"]
    assert card["type"] == "AdaptiveCard" and "1 anomaly" in card["body"][0]["text"]

    calls = []
    live = TeamsWebhookNotifier(dry_run=False, env={"TEAMS_WEBHOOK_URL": "https://example.invalid/hook"},
                                transport=lambda url, body: calls.append((url, body)) or 200)
    live.notify([alert])
    assert calls and calls[0][0] == "https://example.invalid/hook"

    with pytest.raises(RuntimeError, match="TEAMS_WEBHOOK_URL"):
        TeamsWebhookNotifier(dry_run=False, env={}).notify([alert])


def test_alert_text():
    a = Alert("orders", "2025-03-14", 90.0, 200.0, 135.0, 270.0, "rolling_zscore")
    assert "below" in a.text() and "-55.0%" in a.text()
