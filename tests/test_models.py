import pytest
from decimal import Decimal
from datetime import datetime, timezone

from trading.models import (
    Order,
    OrderSide,
    OrderStatus,
    AssetClass,
    Instrument,
    Position,
)


@pytest.fixture
def aapl() -> Instrument:
    return Instrument(
        symbol="AAPL",
        asset_class=AssetClass.EQUITY,
        currency="USD",
        tick_size=Decimal("0.01"),
    )


@pytest.fixture
def pending_buy(aapl: Instrument) -> Order:
    return Order(
        order_id="test-order-1",
        instrument=aapl,
        side=OrderSide.BUY,
        quantity=Decimal("100"),
        limit_price=Decimal("180.00"),
        created_at=datetime.now(tz=timezone.utc),
    )


class TestInstrument:
    def test_valid_construction(self, aapl: Instrument) -> None:
        assert aapl.symbol == "AAPL"
        assert aapl.asset_class == AssetClass.EQUITY

    def test_empty_symbol_raises(self) -> None:
        with pytest.raises(ValueError, match="symbol cannot be empty"):
            Instrument(
                symbol="",
                asset_class=AssetClass.EQUITY,
                currency="USD",
                tick_size=Decimal("0.01"),
            )

    def test_zero_tick_size_raises(self) -> None:
        with pytest.raises(ValueError, match="tick_size must be positive"):
            Instrument(
                symbol="X",
                asset_class=AssetClass.FX,
                currency="USD",
                tick_size=Decimal("0"),
            )


class TestOrder:
    def test_initial_state(self, pending_buy: Order) -> None:
        assert pending_buy.status == OrderStatus.PENDING
        assert pending_buy.filled_quantity == Decimal("0")
        assert pending_buy.average_fill_price is None
        assert pending_buy.remaining_quantity == Decimal("100")

    def test_is_not_market_order_when_limit_set(self, pending_buy: Order) -> None:
        assert not pending_buy.is_market_order

    def test_is_market_order_when_no_limit(self, aapl: Instrument) -> None:
        order = Order(
            order_id="mkt-1",
            instrument=aapl,
            side=OrderSide.BUY,
            quantity=Decimal("50"),
            limit_price=None,
            created_at=datetime.now(tz=timezone.utc),
        )
        assert order.is_market_order

    def test_zero_quantity_raises(self, aapl: Instrument) -> None:
        with pytest.raises(ValueError, match="quantity must be positive"):
            Order(
                order_id="bad-1",
                instrument=aapl,
                side=OrderSide.BUY,
                quantity=Decimal("0"),
                limit_price=None,
                created_at=datetime.now(tz=timezone.utc),
            )

    def test_partial_fill_updates_state(self, pending_buy: Order) -> None:
        pending_buy.fill(Decimal("40"), Decimal("179.50"))

        assert pending_buy.status == OrderStatus.PARTIALLY_FILLED
        assert pending_buy.filled_quantity == Decimal("40")
        assert pending_buy.remaining_quantity == Decimal("60")
        assert pending_buy.average_fill_price == Decimal("179.50")

    def test_full_fill_marks_filled(self, pending_buy: Order) -> None:
        pending_buy.fill(Decimal("100"), Decimal("180.00"))
        assert pending_buy.status == OrderStatus.FILLED
        assert pending_buy.remaining_quantity == Decimal("0")

    def test_average_price_computed_correctly_across_two_fills(self, pending_buy: Order) -> None:
        pending_buy.fill(Decimal("60"), Decimal("180.00"))
        pending_buy.fill(Decimal("40"), Decimal("181.00"))

        expected_avg = (Decimal("60") * Decimal("180.00") + Decimal("40") * Decimal("181.00")) / Decimal("100")
        assert pending_buy.average_fill_price == expected_avg

    def test_overfill_raises(self, pending_buy: Order) -> None:
        with pytest.raises(ValueError, match="exceeds remaining quantity"):
            pending_buy.fill(Decimal("101"), Decimal("180.00"))

    def test_negative_fill_qty_raises(self, pending_buy: Order) -> None:
        with pytest.raises(ValueError, match="must be positive"):
            pending_buy.fill(Decimal("-1"), Decimal("180.00"))


class TestPosition:
    def test_market_value(self, aapl: Instrument) -> None:
        pos = Position(
            instrument=aapl,
            quantity=Decimal("200"),
            average_cost=Decimal("170.00"),
            account_id="acc-1",
        )
        assert pos.market_value(Decimal("185.00")) == Decimal("37000.00")

    def test_unrealized_pnl_profit(self, aapl: Instrument) -> None:
        pos = Position(
            instrument=aapl,
            quantity=Decimal("100"),
            average_cost=Decimal("150.00"),
            account_id="acc-1",
        )
        assert pos.unrealized_pnl(Decimal("160.00")) == Decimal("1000.00")

    def test_unrealized_pnl_loss(self, aapl: Instrument) -> None:
        pos = Position(
            instrument=aapl,
            quantity=Decimal("100"),
            average_cost=Decimal("160.00"),
            account_id="acc-1",
        )
        assert pos.unrealized_pnl(Decimal("150.00")) == Decimal("-1000.00")

    def test_buy_updates_average_cost(self, aapl: Instrument) -> None:
        pos = Position(
            instrument=aapl,
            quantity=Decimal("100"),
            average_cost=Decimal("100.00"),
            account_id="acc-1",
        )
        pos.update(Decimal("100"), Decimal("120.00"))
        assert pos.quantity == Decimal("200")
        assert pos.average_cost == Decimal("110.00")

    def test_sell_reduces_quantity_without_changing_cost(self, aapl: Instrument) -> None:
        pos = Position(
            instrument=aapl,
            quantity=Decimal("200"),
            average_cost=Decimal("100.00"),
            account_id="acc-1",
        )
        pos.update(Decimal("-50"), Decimal("130.00"))
        assert pos.quantity == Decimal("150")
        assert pos.average_cost == Decimal("100.00")

    def test_sell_more_than_held_raises(self, aapl: Instrument) -> None:
        pos = Position(
            instrument=aapl,
            quantity=Decimal("50"),
            average_cost=Decimal("100.00"),
            account_id="acc-1",
        )
        with pytest.raises(ValueError, match="cannot go negative"):
            pos.update(Decimal("-100"), Decimal("110.00"))
