"""Anomaly detectors for daily KPI series.

Every detector builds its baseline only from PAST observations (the window is
shifted by one), so today's spike never inflates the baseline it is judged
against. Each returns a DataFrame indexed like the input with columns:
value, expected, lower, upper, score, is_anomaly.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np
import pandas as pd


class Detector(ABC):
    name = "base"

    @abstractmethod
    def detect(self, series: pd.Series) -> pd.DataFrame: ...

    @staticmethod
    def _frame(series, expected, lower, upper, score) -> pd.DataFrame:
        out = pd.DataFrame({"value": series, "expected": expected, "lower": lower,
                            "upper": upper, "score": score})
        # NaN bounds (not enough history yet) compare False, so those points never alert
        out["is_anomaly"] = (series < lower) | (series > upper)
        return out


class RollingZScore(Detector):
    """Flag points more than ``threshold`` standard deviations from the trailing mean."""
    name = "rolling_zscore"

    def __init__(self, window: int = 28, threshold: float = 3.0, min_periods: int | None = None):
        self.window, self.threshold = window, threshold
        self.min_periods = min_periods or max(7, window // 2)

    def detect(self, series: pd.Series) -> pd.DataFrame:
        past = series.shift(1).rolling(self.window, min_periods=self.min_periods)
        mean, std = past.mean(), past.std(ddof=1)
        std = std.replace(0, np.nan)
        score = (series - mean) / std
        return self._frame(series, mean, mean - self.threshold * std, mean + self.threshold * std, score)


class IQRDetector(Detector):
    """Tukey fences on a trailing window: outside [Q1 - k*IQR, Q3 + k*IQR]."""
    name = "iqr"

    def __init__(self, window: int = 28, k: float = 1.5, min_periods: int | None = None):
        self.window, self.k = window, k
        self.min_periods = min_periods or max(7, window // 2)

    def detect(self, series: pd.Series) -> pd.DataFrame:
        past = series.shift(1).rolling(self.window, min_periods=self.min_periods)
        q1, q3, med = past.quantile(0.25), past.quantile(0.75), past.median()
        iqr = q3 - q1
        lower, upper = q1 - self.k * iqr, q3 + self.k * iqr
        score = (series - med) / iqr.replace(0, np.nan)
        return self._frame(series, med, lower, upper, score)


class SeasonalBaseline(Detector):
    """Compare each day with the same weekday in the previous ``weeks`` weeks.

    Expected = median of those same-weekday values; spread = scaled median
    absolute deviation (robust to earlier anomalies). Handles weekly seasonality
    that makes a plain rolling z-score flag every Saturday.
    """
    name = "seasonal_baseline"

    def __init__(self, season_length: int = 7, weeks: int = 4, threshold: float = 3.5,
                 min_rel_spread: float = 0.04):
        self.season_length, self.weeks, self.threshold = season_length, weeks, threshold
        self.min_rel_spread = min_rel_spread   # floor so a very stable history doesn't alert on noise

    def detect(self, series: pd.Series) -> pd.DataFrame:
        lags = pd.concat([series.shift(self.season_length * k) for k in range(1, self.weeks + 1)], axis=1)
        enough = lags.notna().sum(axis=1) >= max(2, self.weeks - 1)
        expected = lags.median(axis=1).where(enough)
        mad = lags.sub(expected, axis=0).abs().median(axis=1) * 1.4826
        spread = np.maximum(mad, expected.abs() * self.min_rel_spread)
        score = (series - expected) / spread
        return self._frame(series, expected, expected - self.threshold * spread,
                           expected + self.threshold * spread, score)


class StaticThreshold(Detector):
    """Business guard-rails, e.g. conversion rate must stay between 1% and 10%."""
    name = "static_threshold"

    def __init__(self, min_value: float | None = None, max_value: float | None = None):
        self.min_value, self.max_value = min_value, max_value

    def detect(self, series: pd.Series) -> pd.DataFrame:
        lower = pd.Series(-np.inf if self.min_value is None else self.min_value, index=series.index)
        upper = pd.Series(np.inf if self.max_value is None else self.max_value, index=series.index)
        expected = pd.Series(np.nan, index=series.index)   # no statistical expectation
        return self._frame(series, expected, lower, upper, pd.Series(np.nan, index=series.index))


DETECTORS = {cls.name: cls for cls in (RollingZScore, IQRDetector, SeasonalBaseline, StaticThreshold)}


def make_detector(spec: dict) -> Detector:
    spec = dict(spec)
    kind = spec.pop("method")
    if kind not in DETECTORS:
        raise ValueError(f"unknown method '{kind}', choose from {sorted(DETECTORS)}")
    return DETECTORS[kind](**spec)
