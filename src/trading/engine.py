from __future__ import annotations

from decimal import Decimal
from datetime import datetime, timezone
from typing import Protocol, Optional
from uuid import uuid4

from .models import Order, OrderSide, OrderStatus, Instrument, Position


class PriceSource(Protocol):
    def get_price(self, symbol: str) -> Optional[Decimal]:
        ...


class OrderValidator(Protocol):
    def validate(self, order: Order) -> tuple[bool, str]:
        ...


class InMemoryPriceSource:
    def __init__(self, prices: dict[str, Decimal]) -> None:
        self._prices = prices

    def get_price(self, symbol: str) -> Optional[Decimal]:
        return self._prices.get(symbol)

    def update_price(self, symbol: str, price: Decimal) -> None:
        if price <= Decimal("0"):
            raise ValueError(f"price for {symbol} must be positive")
        self._prices[symbol] = price


class BasicOrderValidator:
    def __init__(self, max_order_value: Decimal) -> None:
        self._max_order_value = max_order_value

    def validate(self, order: Order) -> tuple[bool, str]:
        if order.status != OrderStatus.PENDING:
            return False, f"order {order.order_id} is not in PENDING state"

        if order.limit_price is not None:
            notional = order.quantity * order.limit_price
            if notional > self._max_order_value:
                return False, f"order notional {notional} exceeds limit {self._max_order_value}"

        return True, ""


class OrderBook:
    def __init__(
        self,
        price_source: PriceSource,
        validator: OrderValidator,
    ) -> None:
        self._price_source = price_source
        self._validator = validator
        self._orders: dict[str, Order] = {}
        self._positions: dict[str, Position] = {}

    def submit(self, order: Order) -> tuple[bool, str]:
        ok, reason = self._validator.validate(order)
        if not ok:
            order.status = OrderStatus.REJECTED
            return False, reason

        self._orders[order.order_id] = order
        self._try_fill(order)
        return True, ""

    def _try_fill(self, order: Order) -> None:
        market_price = self._price_source.get_price(order.instrument.symbol)
        if market_price is None:
            return

        if order.is_market_order:
            fill_price = market_price
        else:
            limit = order.limit_price
            assert limit is not None
            if order.side == OrderSide.BUY and limit >= market_price:
                fill_price = market_price
            elif order.side == OrderSide.SELL and limit <= market_price:
                fill_price = market_price
            else:
                return

        order.fill(order.remaining_quantity, fill_price)
        self._apply_to_position(order, fill_price)

    def _apply_to_position(self, order: Order, fill_price: Decimal) -> None:
        key = f"{order.instrument.symbol}:{order.order_id.split('-')[0]}"
        signed_qty = order.filled_quantity if order.side == OrderSide.BUY else -order.filled_quantity

        if key not in self._positions:
            self._positions[key] = Position(
                instrument=order.instrument,
                quantity=Decimal("0"),
                average_cost=fill_price,
                account_id=order.order_id.split("-")[0],
            )

        existing = self._positions[key]
        if existing.quantity + signed_qty < Decimal("0"):
            return

        existing.update(signed_qty, fill_price)

    def get_order(self, order_id: str) -> Optional[Order]:
        return self._orders.get(order_id)

    def get_open_orders(self) -> list[Order]:
        return [
            o for o in self._orders.values()
            if o.status in (OrderStatus.PENDING, OrderStatus.PARTIALLY_FILLED)
        ]

    def cancel(self, order_id: str) -> bool:
        order = self._orders.get(order_id)
        if order is None:
            return False
        if order.status not in (OrderStatus.PENDING, OrderStatus.PARTIALLY_FILLED):
            return False
        order.status = OrderStatus.CANCELLED
        return True


def make_order(
    instrument: Instrument,
    side: OrderSide,
    quantity: Decimal,
    limit_price: Optional[Decimal] = None,
) -> Order:
    return Order(
        order_id=str(uuid4()),
        instrument=instrument,
        side=side,
        quantity=quantity,
        limit_price=limit_price,
        created_at=datetime.now(tz=timezone.utc),
    )
