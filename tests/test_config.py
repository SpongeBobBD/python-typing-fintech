import json
import pytest
from decimal import Decimal
from pathlib import Path

from utils.config import load_config, get_decimal


class TestLoadConfig:
    def test_defaults_when_no_path(self) -> None:
        config = load_config()
        assert config["environment"] == "development"
        assert config["trading"]["max_order_notional"] == "500000"
        assert config["trading"]["allow_short_selling"] is False

    def test_defaults_when_path_does_not_exist(self, tmp_path: Path) -> None:
        config = load_config(tmp_path / "missing.json")
        assert config["log_level"] == "INFO"

    def test_override_from_file(self, tmp_path: Path) -> None:
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text(json.dumps({
            "environment": "production",
            "trading": {"max_order_notional": "750000"},
        }))

        config = load_config(cfg_file)
        assert config["environment"] == "production"
        assert config["trading"]["max_order_notional"] == "750000"
        # unspecified nested keys fall back to defaults
        assert config["trading"]["max_position_qty"] == "10000"


class TestGetDecimal:
    def test_converts_string_to_decimal(self) -> None:
        config = load_config()
        value = get_decimal(config["trading"], "max_order_notional")
        assert value == Decimal("500000")
        assert isinstance(value, Decimal)

    def test_concentration_limit_parses(self) -> None:
        config = load_config()
        value = get_decimal(config["trading"], "concentration_limit_pct")
        assert value == Decimal("0.20")
