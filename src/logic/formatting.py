from decimal import ROUND_HALF_UP, Decimal


def format_inr(amount: int | float) -> str:
    """1300 -> "₹1,300", 1234567 -> "₹12,34,567" (Indian digit grouping, no paise)."""
    rounded = int(Decimal(str(amount)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    digits = str(abs(rounded))
    head, groups = digits[:-3], [digits[-3:]]
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return f"{'-' if rounded < 0 else ''}₹{','.join(groups)}"


def one_decimal(value: float) -> str:
    """12.5 -> "12.5", 50.0 -> "50"."""
    return str(Decimal(value).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)).removesuffix(".0")


def format_percent(value: float | None) -> str:
    """0.125 -> "12.5%", 0.5 -> "50%", None (zero denominator) -> "N/A"."""
    return "N/A" if value is None else f"{one_decimal(value * 100)}%"


def format_confidence(value: float) -> str:
    return f"{value:.2f}"
