"""Config-driven data quality framework (pandas backend; PySpark adapter documented)."""
from .engine import ValidationEngine, ValidationRun, load_config, load_datasets
from .rules import REGISTRY, register

__all__ = ["ValidationEngine", "ValidationRun", "load_config", "load_datasets", "REGISTRY", "register"]
