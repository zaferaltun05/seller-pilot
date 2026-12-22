from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

TWO_DP = Decimal("0.01")
HUNDRED = Decimal("100")


def D(value: str | int | float | Decimal | None, default: str = "0.00") -> Decimal:
    """Safely convert any numeric input into an exact Decimal (never float-accumulated)."""
    if value is None or value == "":
        return Decimal(default)
    if isinstance(value, Decimal):
        return value
    try:
        cleaned = str(value).strip().replace(",", ".") if isinstance(value, str) else str(value)
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        raise ValueError(f"Invalid decimal amount: '{value}'")


def money(value: Decimal) -> Decimal:
    return value.quantize(TWO_DP, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class FeeRule:
    id: str
    shop: str
    name: str
    percent_rate: Decimal  # e.g. 9.50 for 9.5%
    fixed_fee: Decimal     # e.g. 0.45
    min_fee: Decimal       # e.g. 0.00
    tax_percent: Decimal   # e.g. 0.00 or 20.00
    note: str = ""


@dataclass(frozen=True)
class OrderBreakdown:
    order_id: str
    revenue: Decimal
    cogs: Decimal
    shipping_cost: Decimal
    commission_fee: Decimal
    tax_amount: Decimal
    ad_cost: Decimal
    refund_amount: Decimal
    net_profit: Decimal
    margin_pct: Decimal
    is_loss: bool

    def to_dict(self) -> dict[str, str | bool]:
        return {
            "order_id": self.order_id,
            "revenue": f"{self.revenue:.2f}",
            "cogs": f"{self.cogs:.2f}",
            "shipping_cost": f"{self.shipping_cost:.2f}",
            "commission_fee": f"{self.commission_fee:.2f}",
            "tax_amount": f"{self.tax_amount:.2f}",
            "ad_cost": f"{self.ad_cost:.2f}",
            "refund_amount": f"{self.refund_amount:.2f}",
            "net_profit": f"{self.net_profit:.2f}",
            "margin_pct": f"{self.margin_pct:.2f}",
            "is_loss": self.is_loss,
        }


def compute_order_profit(
    order_id: str,
    qty: int,
    gross_amount: Decimal,
    shipping_charged: Decimal,
    unit_cost: Decimal,
    shipping_cost: Decimal,
    ad_cost: Decimal,
    refund_amount: Decimal,
    rule: FeeRule,
) -> OrderBreakdown:
    revenue = money(gross_amount + shipping_charged)
    cogs = money(unit_cost * Decimal(max(0, qty)))

    raw_fee = money((revenue * rule.percent_rate / HUNDRED) + rule.fixed_fee)
    commission_fee = max(raw_fee, money(rule.min_fee)) if revenue > 0 else Decimal("0.00")
    tax_amount = money(revenue * rule.tax_percent / HUNDRED) if rule.tax_percent > 0 else Decimal("0.00")

    net = money(revenue - cogs - shipping_cost - commission_fee - tax_amount - ad_cost - refund_amount)
    margin = money((net / revenue) * HUNDRED) if revenue > 0 else Decimal("0.00")

    return OrderBreakdown(
        order_id=order_id,
        revenue=revenue,
        cogs=cogs,
        shipping_cost=money(shipping_cost),
        commission_fee=commission_fee,
        tax_amount=tax_amount,
        ad_cost=money(ad_cost),
        refund_amount=money(refund_amount),
        net_profit=net,
        margin_pct=margin,
        is_loss=net < Decimal("0.00"),
    )


def calculate_break_even_price(
    unit_cost: Decimal,
    shipping_cost: Decimal,
    percent_rate: Decimal,
    fixed_fee: Decimal,
    tax_percent: Decimal = Decimal("0"),
    ad_cost: Decimal = Decimal("0"),
) -> Decimal:
    """Exact break-even selling price where net_profit == 0."""
    denom = Decimal("1") - (percent_rate + tax_percent) / HUNDRED
    if denom <= Decimal("0.01"):
        raise ValueError("Combined commission and tax rate must be less than 99%.")
    return money((unit_cost + shipping_cost + fixed_fee + ad_cost) / denom)


def suggest_price_for_margin(
    unit_cost: Decimal,
    shipping_cost: Decimal,
    percent_rate: Decimal,
    fixed_fee: Decimal,
    tax_percent: Decimal,
    target_margin_pct: Decimal,
    ad_cost: Decimal = Decimal("0"),
) -> Decimal:
    """Exact selling price needed to achieve target_margin_pct net profit margin."""
    denom = Decimal("1") - (percent_rate + tax_percent + target_margin_pct) / HUNDRED
    if denom <= Decimal("0.01"):
        raise ValueError("Combined commission, tax, and target margin must be less than 99%.")
    return money((unit_cost + shipping_cost + fixed_fee + ad_cost) / denom)


def simulate_discount(
    base_price: Decimal,
    discount_pct: Decimal,
    shipping_charged: Decimal,
    free_shipping: bool,
    unit_cost: Decimal,
    shipping_cost: Decimal,
    rule: FeeRule,
    ad_cost: Decimal = Decimal("0"),
) -> dict[str, str | bool]:
    discounted_price = money(base_price * (HUNDRED - discount_pct) / HUNDRED)
    eff_shipping_charged = Decimal("0.00") if free_shipping else shipping_charged
    breakdown = compute_order_profit(
        order_id="sim",
        qty=1,
        gross_amount=discounted_price,
        shipping_charged=eff_shipping_charged,
        unit_cost=unit_cost,
        shipping_cost=shipping_cost,
        ad_cost=ad_cost,
        refund_amount=Decimal("0.00"),
        rule=rule,
    )
    break_even = calculate_break_even_price(unit_cost, shipping_cost, rule.percent_rate, rule.fixed_fee, rule.tax_percent, ad_cost)
    suggested_25 = suggest_price_for_margin(unit_cost, shipping_cost, rule.percent_rate, rule.fixed_fee, rule.tax_percent, Decimal("25"), ad_cost)
    return {
        "discounted_price": f"{discounted_price:.2f}",
        "break_even_price": f"{break_even:.2f}",
        "suggested_25pct_price": f"{suggested_25:.2f}",
        **breakdown.to_dict(),
    }


def calculate_desi(length_cm: Decimal, width_cm: Decimal, height_cm: Decimal, divisor: Decimal = Decimal("3000")) -> Decimal:
    """Calculate volumetric weight (desi) with editable divisor (default 3000 for TR / 5000 international)."""
    if length_cm <= 0 or width_cm <= 0 or height_cm <= 0 or divisor <= 0:
        raise ValueError("Dimensions and divisor must be positive numbers.")
    return money((length_cm * width_cm * height_cm) / divisor)
