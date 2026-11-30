"""Reporting-period arithmetic for scheduled runs.

A scheduler (cron, Windows Task Scheduler, Fabric notebook schedule, Airflow)
only says "run now". These helpers turn the run date into the closed period the
report should cover and the comparison period before it.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Period:
    label: str
    start: date   # inclusive
    end: date     # inclusive

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


def _month_start(d: date) -> date:
    return d.replace(day=1)


def report_periods(frequency: str, run_date: date) -> tuple[Period, Period]:
    """Return (current, previous) closed periods for a run on ``run_date``.

    daily   -> yesterday vs the day before
    weekly  -> last full Monday-Sunday week vs the week before
    monthly -> last full calendar month vs the month before
    """
    if frequency == "daily":
        cur = run_date - timedelta(days=1)
        prev = cur - timedelta(days=1)
        return Period(f"{cur:%Y-%m-%d}", cur, cur), Period(f"{prev:%Y-%m-%d}", prev, prev)
    if frequency == "weekly":
        this_monday = run_date - timedelta(days=run_date.weekday())
        start = this_monday - timedelta(days=7)
        end = this_monday - timedelta(days=1)
        p_start, p_end = start - timedelta(days=7), start - timedelta(days=1)
        iso = start.isocalendar()
        piso = p_start.isocalendar()
        return (Period(f"{iso[0]}-W{iso[1]:02d}", start, end),
                Period(f"{piso[0]}-W{piso[1]:02d}", p_start, p_end))
    if frequency == "monthly":
        end = _month_start(run_date) - timedelta(days=1)
        start = _month_start(end)
        p_end = start - timedelta(days=1)
        p_start = _month_start(p_end)
        return Period(f"{start:%Y-%m}", start, end), Period(f"{p_start:%Y-%m}", p_start, p_end)
    raise ValueError(f"frequency must be daily, weekly or monthly, got '{frequency}'")
