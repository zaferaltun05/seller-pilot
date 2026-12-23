"""Money rules. Everything is Decimal; nothing here knows about files, databases or the web."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import re
from typing import NamedTuple

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
HUNDRED = Decimal(100)
LIMIT = Decimal(10) ** 12


class InputError(ValueError):
    """A problem that the user can fix. The page translates the key."""

    def __init__(self, key: str, detail: object = ""):
        super().__init__(f"{key}: {detail}" if detail != "" else key)
        self.key = key
        self.detail = str(detail)


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _checked(text: str, original: object) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise InputError("badNumber", original) from None
    if not value.is_finite() or abs(value) >= LIMIT:
        raise InputError("badNumber", original)
    return value


def number(value: object, *, minimum: Decimal | None = ZERO, maximum: Decimal | None = None) -> Decimal:
    """A rate or measure typed by a person: a comma or a dot is always the decimal sign."""
    text = str(value if value is not None else "").strip().replace(",", ".")
    if not re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)", text):
        raise InputError("badNumber", value)
    result = _checked(text, value)
    if (minimum is not None and result < minimum) or (maximum is not None and result > maximum):
        raise InputError("outOfRange", value)
    return result


def whole(value: object, *, minimum: int = 0) -> int:
    result = number(value, minimum=None)
    if result != result.to_integral_value():
        raise InputError("notWhole", value)
    if result < minimum:
        raise InputError("outOfRange", value)
    return int(result)


def money(value: object, decimal: str | None = None, *, negative: bool = False) -> Decimal:
    """An amount as people and files write it: 1.234,56 or 1,234.56 or $12.50.

    `decimal` is the decimal sign of the file. Without it, "1,234" could mean two things and is refused.
    """
    if isinstance(value, Decimal):
        result = _checked(str(value), value)
    else:
        text = str(value if value is not None else "").strip()
        text = re.sub(r"^(?:[A-Z]{3}|TL|[$€£₺¥])\s*(?=[-+(\d.,])|(?<=[\d.,)])\s*(?:[A-Z]{3}|TL|[$€£₺¥])$", "", text)
        text = re.sub(r"(?<=\d)[\s'’](?=\d{3}(?!\d))", "", text)
        if re.fullmatch(r"\(.+\)", text):
            text = "-" + text[1:-1]
        if not re.fullmatch(r"[+-]?[\d.,]*\d[\d.,]*", text):
            raise InputError("badNumber", value)
        sign = decimal or decimal_sign(text)
        if sign is None and re.search(r"[.,]", text):
            raise InputError("ambiguousNumber", value)
        if sign:
            other = "," if sign == "." else "."
            whole_part, _, rest = text.partition(sign)
            if sign in rest or other in rest or (other in whole_part and not re.fullmatch(rf"[+-]?\d{{1,3}}(\{other}\d{{3}})+", whole_part)):
                raise InputError("badNumber", value)
            text = whole_part.replace(other, "") + "." + (rest or "0")
        result = _checked(text, value)
    if result < 0 and not negative:
        raise InputError("outOfRange", value)
    return cents(result)


def decimal_sign(text: str) -> str | None:
    """The decimal sign of one amount, or None if it has none or could be read in two ways."""
    comma, dot = text.rfind(","), text.rfind(".")
    if comma >= 0 and dot >= 0:
        return "," if comma > dot else "."
    sign = "," if comma >= 0 else "." if dot >= 0 else None
    if sign is None:
        return None
    if text.count(sign) > 1:
        return "." if sign == "," else ","
    return None if len(text) - text.rfind(sign) - 1 == 3 else sign


@dataclass(frozen=True)
class Rule:
    """Fees and taxes of a shop from a date on. All rates are entered by the user."""

    percent: Decimal = ZERO
    fixed: Decimal = ZERO
    minimum: Decimal = ZERO
    tax_percent: Decimal = ZERO
    customs_percent: Decimal = ZERO

    def fee(self, revenue: Decimal) -> Decimal:
        if revenue <= 0:
            return ZERO
        return max(cents(revenue * self.percent / HUNDRED + self.fixed), self.minimum)


class Figures(NamedTuple):
    revenue: Decimal
    refund: Decimal
    goods: Decimal
    shipping: Decimal
    fee: Decimal
    tax: Decimal
    customs: Decimal
    ads: Decimal

    @property
    def profit(self) -> Decimal:
        return self.revenue - self.refund - self.costs

    @property
    def costs(self) -> Decimal:
        return self.goods + self.shipping + self.fee + self.tax + self.customs + self.ads

    def times(self, rate: Decimal) -> Figures:
        """In another currency. Each part is rounded, so the profit stays the sum of the shown parts."""
        return Figures(*(cents(value * rate) for value in self))

    def texts(self) -> dict[str, str]:
        out = {name: str(value) for name, value in zip(PARTS, self)}
        return out | {"profit": str(self.profit), "margin": str(margin(self.profit, self.revenue - self.refund))}


PARTS = Figures._fields
NOTHING = Figures(*[ZERO] * len(PARTS))


def margin(profit: Decimal, revenue: Decimal) -> Decimal:
    return cents(profit / revenue * HUNDRED) if revenue > 0 else ZERO


def order_figures(*, items: Decimal, discount: Decimal, shipping_charged: Decimal, goods: Decimal, shipping: Decimal, ads: Decimal, refund: Decimal, fee_returned: Decimal, rule: Rule) -> Figures:
    """The shop takes its fee from what the buyer paid. After a refund it returns only what the user entered."""
    revenue = items - discount + shipping_charged
    return Figures(
        revenue=revenue,
        refund=refund,
        goods=goods,
        shipping=shipping,
        fee=rule.fee(revenue) - fee_returned,
        tax=cents((revenue - refund) * rule.tax_percent / HUNDRED),
        customs=cents(goods * rule.customs_percent / HUNDRED),
        ads=ads,
    )


def share(total: Decimal, parts: int) -> list[Decimal]:
    """Splits an amount so that the parts give exactly the total again."""
    every, rest = divmod(int(total * 100), parts)
    return [Decimal(every + (1 if i < rest else 0)) / HUNDRED for i in range(parts)]


def split(total: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """Splits an amount by weight. The parts give exactly the total again."""
    whole_weight = sum(weights)
    if not whole_weight:
        weights, whole_weight = [Decimal(1)] * len(weights), Decimal(len(weights))
    result, seen, given = [], ZERO, ZERO
    for weight in weights:
        seen += weight
        part = cents(total * seen / whole_weight) - given
        given += part
        result.append(part)
    return result


def price_for(rule: Rule, *, goods: Decimal, shipping: Decimal, ads: Decimal, shipping_charged: Decimal = ZERO, target: Decimal = ZERO) -> Decimal:
    """The lowest item price that leaves `target` percent of the revenue as profit. 0 is break-even."""
    costs = goods + shipping + ads + cents(goods * rule.customs_percent / HUNDRED)
    keep = 1 - (rule.tax_percent + target) / HUNDRED
    after_fee = keep - rule.percent / HUNDRED
    if after_fee <= 0:
        raise InputError("impossibleTarget", rule.percent + rule.tax_percent + target)
    revenue = max((costs + rule.fixed) / after_fee, (costs + rule.minimum) / keep)
    return max(cents(revenue - shipping_charged), ZERO)


def simulate(rule: Rule, *, price: Decimal, discount: Decimal, shipping_charged: Decimal, free_shipping: bool, goods: Decimal, shipping: Decimal, ads: Decimal, target: Decimal) -> dict:
    def at(amount: Decimal, charged: Decimal) -> dict[str, str]:
        figures = order_figures(items=amount, discount=ZERO, shipping_charged=charged, goods=goods, shipping=shipping, ads=ads, refund=ZERO, fee_returned=ZERO, rule=rule)
        return figures.texts() | {"price": str(amount)}

    charged = ZERO if free_shipping else shipping_charged
    known = {"goods": goods, "shipping": shipping, "ads": ads, "shipping_charged": charged}
    result = {"before": at(price, shipping_charged), "after": at(cents(price * (HUNDRED - discount) / HUNDRED), charged), "break_even": str(price_for(rule, **known)), "target": str(target)}
    try:
        result["target_price"] = str(price_for(rule, target=target, **known))
    except InputError:
        result["target_price"] = None
    return result


def desi(length: Decimal, width: Decimal, height: Decimal, divisor: Decimal, weight: Decimal = ZERO) -> dict[str, str]:
    """Volumetric weight. Carriers charge the larger one of volume and scale."""
    if min(length, width, height, divisor) <= 0:
        raise InputError("outOfRange", 0)
    with localcontext() as context:
        context.prec = 40
        volume = cents(length * width * height / divisor)
    return {"desi": str(volume), "charged": str(max(volume, cents(weight)))}
