from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol, Sequence

from trading.models import Order, OrderSide, Position


@dataclass(frozen=True)
class RuleResult:
    passed: bool
    rule_name: str
    message: str

    @classmethod
    def ok(cls, rule_name: str) -> RuleResult:
        return cls(passed=True, rule_name=rule_name, message="")

    @classmethod
    def fail(cls, rule_name: str, message: str) -> RuleResult:
        return cls(passed=False, rule_name=rule_name, message=message)


@dataclass
class RiskCheckResult:
    approved: bool
    results: list[RuleResult]

    @property
    def failed_rules(self) -> list[RuleResult]:
        return [r for r in self.results if not r.passed]

    def summary(self) -> str:
        if self.approved:
            return "APPROVED"
        reasons = "; ".join(r.message for r in self.failed_rules)
        return f"REJECTED: {reasons}"


class RiskRule(Protocol):
    @property
    def name(self) -> str:
        ...

    def check(
        self,
        order: Order,
        positions: dict[str, Position],
    ) -> RuleResult:
        ...


class MaxNotionalRule:
    def __init__(self, limit: Decimal) -> None:
        self._limit = limit

    @property
    def name(self) -> str:
        return "MaxNotionalRule"

    def check(self, order: Order, positions: dict[str, Position]) -> RuleResult:
        price = order.limit_price or Decimal("0")
        notional = order.quantity * price
        if notional > self._limit:
            return RuleResult.fail(
                self.name,
                f"notional {notional:.2f} exceeds max {self._limit:.2f}",
            )
        return RuleResult.ok(self.name)


class MaxPositionRule:
    def __init__(self, max_qty: Decimal) -> None:
        self._max_qty = max_qty

    @property
    def name(self) -> str:
        return "MaxPositionRule"

    def check(self, order: Order, positions: dict[str, Position]) -> RuleResult:
        existing = positions.get(order.instrument.symbol)
        current_qty = existing.quantity if existing else Decimal("0")

        if order.side == OrderSide.BUY:
            projected = current_qty + order.quantity
            if projected > self._max_qty:
                return RuleResult.fail(
                    self.name,
                    f"projected position {projected} would exceed limit {self._max_qty}",
                )
        return RuleResult.ok(self.name)


class ShortSellingRule:
    def __init__(self, allow_short: bool = False) -> None:
        self._allow_short = allow_short

    @property
    def name(self) -> str:
        return "ShortSellingRule"

    def check(self, order: Order, positions: dict[str, Position]) -> RuleResult:
        if order.side != OrderSide.SELL:
            return RuleResult.ok(self.name)

        existing = positions.get(order.instrument.symbol)
        held = existing.quantity if existing else Decimal("0")

        if order.quantity > held and not self._allow_short:
            return RuleResult.fail(
                self.name,
                f"sell qty {order.quantity} exceeds held {held} and short selling is disabled",
            )
        return RuleResult.ok(self.name)


class ConcentrationRule:
    def __init__(self, max_pct: Decimal, portfolio_value: Decimal) -> None:
        self._max_pct = max_pct
        self._portfolio_value = portfolio_value

    @property
    def name(self) -> str:
        return "ConcentrationRule"

    def check(self, order: Order, positions: dict[str, Position]) -> RuleResult:
        if self._portfolio_value <= Decimal("0"):
            return RuleResult.ok(self.name)

        price = order.limit_price or Decimal("0")
        order_value = order.quantity * price
        concentration = order_value / self._portfolio_value

        if concentration > self._max_pct:
            return RuleResult.fail(
                self.name,
                f"order concentration {concentration:.1%} exceeds limit {self._max_pct:.1%}",
            )
        return RuleResult.ok(self.name)


class RiskEngine:
    def __init__(self, rules: Sequence[RiskRule]) -> None:
        self._rules = list(rules)

    def evaluate(
        self,
        order: Order,
        positions: dict[str, Position],
    ) -> RiskCheckResult:
        results = [rule.check(order, positions) for rule in self._rules]
        approved = all(r.passed for r in results)
        return RiskCheckResult(approved=approved, results=results)

    def add_rule(self, rule: RiskRule) -> None:
        self._rules.append(rule)
