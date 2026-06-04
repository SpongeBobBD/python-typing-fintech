from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from datetime import datetime
from typing import Optional


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    FILLED = "FILLED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


class AssetClass(str, Enum):
    EQUITY = "EQUITY"
    FIXED_INCOME = "FIXED_INCOME"
    FX = "FX"
    CRYPTO = "CRYPTO"


@dataclass
class Instrument:
    symbol: str
    asset_class: AssetClass
    currency: str
    tick_size: Decimal

    def __post_init__(self) -> None:
        if not self.symbol:
            raise ValueError("symbol cannot be empty")
        if self.tick_size <= Decimal("0"):
            raise ValueError("tick_size must be positive")


@dataclass
class Order:
    order_id: str
    instrument: Instrument
    side: OrderSide
    quantity: Decimal
    limit_price: Optional[Decimal]
    created_at: datetime
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: Decimal = field(default_factory=lambda: Decimal("0"))
    average_fill_price: Optional[Decimal] = None

    def __post_init__(self) -> None:
        if self.quantity <= Decimal("0"):
            raise ValueError("quantity must be positive")
        if self.limit_price is not None and self.limit_price <= Decimal("0"):
            raise ValueError("limit_price must be positive when set")

    @property
    def is_market_order(self) -> bool:
        return self.limit_price is None

    @property
    def remaining_quantity(self) -> Decimal:
        return self.quantity - self.filled_quantity

    def fill(self, fill_qty: Decimal, fill_price: Decimal) -> None:
        if fill_qty <= Decimal("0"):
            raise ValueError("fill quantity must be positive")
        if fill_qty > self.remaining_quantity:
            raise ValueError("fill quantity exceeds remaining quantity")

        prev_filled = self.filled_quantity
        self.filled_quantity += fill_qty

        if self.average_fill_price is None:
            self.average_fill_price = fill_price
        else:
            total_value = (self.average_fill_price * prev_filled) + (fill_price * fill_qty)
            self.average_fill_price = total_value / self.filled_quantity

        if self.filled_quantity == self.quantity:
            self.status = OrderStatus.FILLED
        else:
            self.status = OrderStatus.PARTIALLY_FILLED


@dataclass
class Position:
    instrument: Instrument
    quantity: Decimal
    average_cost: Decimal
    account_id: str

    def market_value(self, current_price: Decimal) -> Decimal:
        return self.quantity * current_price

    def unrealized_pnl(self, current_price: Decimal) -> Decimal:
        return (current_price - self.average_cost) * self.quantity

    def update(self, trade_qty: Decimal, trade_price: Decimal) -> None:
        if self.quantity + trade_qty < Decimal("0"):
            raise ValueError("position cannot go negative with this trade")

        if trade_qty > Decimal("0"):
            total_cost = (self.average_cost * self.quantity) + (trade_price * trade_qty)
            new_qty = self.quantity + trade_qty
            self.average_cost = total_cost / new_qty

        self.quantity += trade_qty
