from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import TypedDict, Optional, cast


class TradingConfig(TypedDict):
    max_order_notional: str
    max_position_qty: str
    allow_short_selling: bool
    concentration_limit_pct: str
    portfolio_value: str


class AppConfig(TypedDict):
    trading: TradingConfig
    environment: str
    log_level: str


_DEFAULTS: AppConfig = {
    "trading": {
        "max_order_notional": "500000",
        "max_position_qty": "10000",
        "allow_short_selling": False,
        "concentration_limit_pct": "0.20",
        "portfolio_value": "1000000",
    },
    "environment": "development",
    "log_level": "INFO",
}


def load_config(path: Optional[Path] = None) -> AppConfig:
    if path is not None and path.exists():
        with path.open() as fh:
            data = json.load(fh)
        return _merge(_DEFAULTS, data)
    return cast(AppConfig, dict(_DEFAULTS))


def _merge(base: AppConfig, override: dict[str, object]) -> AppConfig:
    merged: dict[str, object] = dict(base)
    for key, value in override.items():
        existing = merged.get(key)
        if isinstance(existing, dict) and isinstance(value, dict):
            merged[key] = {**existing, **value}
        else:
            merged[key] = value
    return cast(AppConfig, merged)


def get_decimal(config: TradingConfig, key: str) -> Decimal:
    raw = config[key]  # type: ignore[literal-required]
    return Decimal(str(raw))