import pytest
from decimal import Decimal
from datetime import datetime, timezone

from trading.models import Order, OrderSide, OrderStatus, AssetClass, Instrument, Position
from risk.rules import (
    RiskEngine,
    MaxNotionalRule,
    MaxPositionRule,
    ShortSellingRule,
    ConcentrationRule,
)


@pytest.fixture
def equity_instrument() -> Instrument:
    return Instrument(
        symbol="MSFT",
        asset_class=AssetClass.EQUITY,
        currency="USD",
        tick_size=Decimal("0.01"),
    )


def make_order(
    instrument: Instrument,
    side: OrderSide,
    qty: Decimal,
    price: Decimal,
) -> Order:
    return Order(
        order_id="risk-test-001",
        instrument=instrument,
        side=side,
        quantity=qty,
        limit_price=price,
        created_at=datetime.now(tz=timezone.utc),
    )


def make_position(instrument: Instrument, qty: Decimal) -> Position:
    return Position(
        instrument=instrument,
        quantity=qty,
        average_cost=Decimal("300.00"),
        account_id="acc-risk",
    )


class TestMaxNotionalRule:
    def test_passes_when_below_limit(self, equity_instrument: Instrument) -> None:
        rule = MaxNotionalRule(Decimal("100000"))
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("100"), Decimal("900"))
        result = rule.check(order, {})
        assert result.passed

    def test_fails_when_exceeds_limit(self, equity_instrument: Instrument) -> None:
        rule = MaxNotionalRule(Decimal("50000"))
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("100"), Decimal("900"))
        result = rule.check(order, {})
        assert not result.passed
        assert "90000" in result.message

    def test_passes_at_exact_limit(self, equity_instrument: Instrument) -> None:
        rule = MaxNotionalRule(Decimal("90000"))
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("100"), Decimal("900"))
        result = rule.check(order, {})
        assert result.passed


class TestMaxPositionRule:
    def test_passes_with_no_existing_position(self, equity_instrument: Instrument) -> None:
        rule = MaxPositionRule(Decimal("500"))
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("400"), Decimal("300"))
        result = rule.check(order, {})
        assert result.passed

    def test_fails_when_projected_exceeds_limit(self, equity_instrument: Instrument) -> None:
        rule = MaxPositionRule(Decimal("500"))
        existing = make_position(equity_instrument, Decimal("300"))
        positions = {equity_instrument.symbol: existing}
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("300"), Decimal("300"))
        result = rule.check(order, positions)
        assert not result.passed

    def test_sell_order_always_passes(self, equity_instrument: Instrument) -> None:
        rule = MaxPositionRule(Decimal("10"))
        order = make_order(equity_instrument, OrderSide.SELL, Decimal("1000"), Decimal("300"))
        result = rule.check(order, {})
        assert result.passed


class TestShortSellingRule:
    def test_buy_always_passes(self, equity_instrument: Instrument) -> None:
        rule = ShortSellingRule(allow_short=False)
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("100"), Decimal("300"))
        result = rule.check(order, {})
        assert result.passed

    def test_sell_within_held_passes(self, equity_instrument: Instrument) -> None:
        rule = ShortSellingRule(allow_short=False)
        pos = make_position(equity_instrument, Decimal("200"))
        order = make_order(equity_instrument, OrderSide.SELL, Decimal("100"), Decimal("300"))
        result = rule.check(order, {equity_instrument.symbol: pos})
        assert result.passed

    def test_sell_exceeds_held_fails_when_short_disabled(self, equity_instrument: Instrument) -> None:
        rule = ShortSellingRule(allow_short=False)
        pos = make_position(equity_instrument, Decimal("50"))
        order = make_order(equity_instrument, OrderSide.SELL, Decimal("100"), Decimal("300"))
        result = rule.check(order, {equity_instrument.symbol: pos})
        assert not result.passed

    def test_sell_exceeds_held_passes_when_short_enabled(self, equity_instrument: Instrument) -> None:
        rule = ShortSellingRule(allow_short=True)
        order = make_order(equity_instrument, OrderSide.SELL, Decimal("1000"), Decimal("300"))
        result = rule.check(order, {})
        assert result.passed

    def test_sell_with_no_position_fails_when_short_disabled(self, equity_instrument: Instrument) -> None:
        rule = ShortSellingRule(allow_short=False)
        order = make_order(equity_instrument, OrderSide.SELL, Decimal("10"), Decimal("300"))
        result = rule.check(order, {})
        assert not result.passed


class TestConcentrationRule:
    def test_passes_when_below_threshold(self, equity_instrument: Instrument) -> None:
        rule = ConcentrationRule(Decimal("0.20"), Decimal("1000000"))
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("100"), Decimal("300"))
        result = rule.check(order, {})
        assert result.passed

    def test_fails_when_exceeds_threshold(self, equity_instrument: Instrument) -> None:
        rule = ConcentrationRule(Decimal("0.20"), Decimal("100000"))
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("1000"), Decimal("300"))
        result = rule.check(order, {})
        assert not result.passed

    def test_passes_when_portfolio_value_is_zero(self, equity_instrument: Instrument) -> None:
        rule = ConcentrationRule(Decimal("0.10"), Decimal("0"))
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("100"), Decimal("300"))
        result = rule.check(order, {})
        assert result.passed


class TestRiskEngine:
    def test_all_rules_pass(self, equity_instrument: Instrument) -> None:
        engine = RiskEngine([
            MaxNotionalRule(Decimal("500000")),
            MaxPositionRule(Decimal("10000")),
            ShortSellingRule(allow_short=False),
        ])
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("100"), Decimal("300"))
        outcome = engine.evaluate(order, {})
        assert outcome.approved
        assert len(outcome.failed_rules) == 0

    def test_one_failing_rule_rejects_order(self, equity_instrument: Instrument) -> None:
        engine = RiskEngine([
            MaxNotionalRule(Decimal("500000")),
            MaxNotionalRule(Decimal("1000")),
        ])
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("100"), Decimal("300"))
        outcome = engine.evaluate(order, {})
        assert not outcome.approved
        assert len(outcome.failed_rules) == 1

    def test_summary_message_for_approved(self, equity_instrument: Instrument) -> None:
        engine = RiskEngine([MaxNotionalRule(Decimal("999999"))])
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("10"), Decimal("300"))
        outcome = engine.evaluate(order, {})
        assert outcome.summary() == "APPROVED"

    def test_summary_message_for_rejected(self, equity_instrument: Instrument) -> None:
        engine = RiskEngine([MaxNotionalRule(Decimal("100"))])
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("100"), Decimal("300"))
        outcome = engine.evaluate(order, {})
        assert "REJECTED" in outcome.summary()

    def test_empty_rules_approves_everything(self, equity_instrument: Instrument) -> None:
        engine = RiskEngine([])
        order = make_order(equity_instrument, OrderSide.BUY, Decimal("999999"), Decimal("999999"))
        outcome = engine.evaluate(order, {})
        assert outcome.approved
