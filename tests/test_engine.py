import pytest
from decimal import Decimal
from datetime import datetime, timezone

from trading.models import Order, OrderSide, OrderStatus, AssetClass, Instrument
from trading.engine import (
    OrderBook,
    InMemoryPriceSource,
    BasicOrderValidator,
    make_order,
)


@pytest.fixture
def tsla() -> Instrument:
    return Instrument(
        symbol="TSLA",
        asset_class=AssetClass.EQUITY,
        currency="USD",
        tick_size=Decimal("0.01"),
    )


@pytest.fixture
def price_source() -> InMemoryPriceSource:
    return InMemoryPriceSource({"TSLA": Decimal("250.00")})


@pytest.fixture
def order_book(price_source: InMemoryPriceSource) -> OrderBook:
    validator = BasicOrderValidator(max_order_value=Decimal("1000000"))
    return OrderBook(price_source=price_source, validator=validator)


class TestInMemoryPriceSource:
    def test_returns_known_price(self, price_source: InMemoryPriceSource) -> None:
        assert price_source.get_price("TSLA") == Decimal("250.00")

    def test_returns_none_for_unknown_symbol(self, price_source: InMemoryPriceSource) -> None:
        assert price_source.get_price("UNKNOWN") is None

    def test_update_changes_price(self, price_source: InMemoryPriceSource) -> None:
        price_source.update_price("TSLA", Decimal("260.00"))
        assert price_source.get_price("TSLA") == Decimal("260.00")

    def test_update_with_zero_price_raises(self, price_source: InMemoryPriceSource) -> None:
        with pytest.raises(ValueError):
            price_source.update_price("TSLA", Decimal("0"))


class TestOrderBook:
    def test_buy_limit_order_fills_when_price_below_limit(
        self,
        order_book: OrderBook,
        tsla: Instrument,
    ) -> None:
        order = make_order(tsla, OrderSide.BUY, Decimal("10"), Decimal("260.00"))
        accepted, _ = order_book.submit(order)
        assert accepted
        assert order.status == OrderStatus.FILLED

    def test_buy_limit_order_stays_open_when_price_above_limit(
        self,
        order_book: OrderBook,
        tsla: Instrument,
    ) -> None:
        order = make_order(tsla, OrderSide.BUY, Decimal("10"), Decimal("240.00"))
        accepted, _ = order_book.submit(order)
        assert accepted
        assert order.status == OrderStatus.PENDING

    def test_market_buy_fills_immediately(
        self,
        order_book: OrderBook,
        tsla: Instrument,
    ) -> None:
        order = make_order(tsla, OrderSide.BUY, Decimal("5"), None)
        order_book.submit(order)
        assert order.status == OrderStatus.FILLED
        assert order.average_fill_price == Decimal("250.00")

    def test_order_rejected_when_exceeds_notional_limit(
        self,
        tsla: Instrument,
        price_source: InMemoryPriceSource,
    ) -> None:
        validator = BasicOrderValidator(max_order_value=Decimal("1000"))
        book = OrderBook(price_source=price_source, validator=validator)
        order = make_order(tsla, OrderSide.BUY, Decimal("100"), Decimal("260.00"))
        accepted, reason = book.submit(order)
        assert not accepted
        assert order.status == OrderStatus.REJECTED
        assert "exceeds" in reason

    def test_cancel_pending_order(
        self,
        order_book: OrderBook,
        tsla: Instrument,
    ) -> None:
        order = make_order(tsla, OrderSide.BUY, Decimal("10"), Decimal("200.00"))
        order_book.submit(order)
        assert order.status == OrderStatus.PENDING

        cancelled = order_book.cancel(order.order_id)
        assert cancelled
        assert order.status == OrderStatus.CANCELLED

    def test_cancel_nonexistent_order_returns_false(self, order_book: OrderBook) -> None:
        assert not order_book.cancel("does-not-exist")

    def test_cancel_filled_order_returns_false(
        self,
        order_book: OrderBook,
        tsla: Instrument,
    ) -> None:
        order = make_order(tsla, OrderSide.BUY, Decimal("10"), Decimal("260.00"))
        order_book.submit(order)
        assert order.status == OrderStatus.FILLED
        assert not order_book.cancel(order.order_id)

    def test_get_open_orders_excludes_filled(
        self,
        order_book: OrderBook,
        tsla: Instrument,
    ) -> None:
        filled = make_order(tsla, OrderSide.BUY, Decimal("10"), Decimal("260.00"))
        pending = make_order(tsla, OrderSide.BUY, Decimal("10"), Decimal("200.00"))
        order_book.submit(filled)
        order_book.submit(pending)

        open_orders = order_book.get_open_orders()
        ids = [o.order_id for o in open_orders]
        assert pending.order_id in ids
        assert filled.order_id not in ids

    def test_sell_limit_fills_when_price_above_limit(
        self,
        order_book: OrderBook,
        tsla: Instrument,
        price_source: InMemoryPriceSource,
    ) -> None:
        price_source.update_price("TSLA", Decimal("300.00"))
        order = make_order(tsla, OrderSide.SELL, Decimal("5"), Decimal("280.00"))
        order_book.submit(order)
        assert order.status == OrderStatus.FILLED
