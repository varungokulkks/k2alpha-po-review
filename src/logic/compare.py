from .formatting import format_inr, one_decimal
from .models import FieldCheck, PoFields, Quote, Reason

# Below this, the extracted price is flagged as low confidence in the UI and in follow-up drafts.
# It is deliberately NOT used by the clearance rules: in the sample data a scan was misread at 0.98
# confidence (PO-006) while another was read correctly at 0.62 (PO-007).
LOW_CONFIDENCE_THRESHOLD = 0.8


def compare_to_quote(po: PoFields, quote: Quote) -> list[FieldCheck]:
    return [
        FieldCheck(field="sku", label="SKU", po_display=po.sku, quote_display=quote.sku, match=po.sku == quote.sku),
        FieldCheck(
            field="quantity",
            label="Quantity",
            po_display=str(po.quantity),
            quote_display=str(quote.quantity),
            match=po.quantity == quote.quantity,
        ),
        FieldCheck(
            field="unitPrice",
            label="Unit price",
            po_display=format_inr(po.unit_price),
            quote_display=format_inr(quote.unit_price),
            match=po.unit_price == quote.unit_price,
        ),
    ]


def is_exact_match(po: PoFields, quote: Quote) -> bool:
    return all(check.match for check in compare_to_quote(po, quote))


def is_low_confidence_scan(po: PoFields) -> bool:
    return po.source == "scan" and po.price_confidence < LOW_CONFIDENCE_THRESHOLD


def mismatch_reasons(po: PoFields, quote: Quote) -> list[Reason]:
    """One reason per mismatched field, with the concrete values and the size of the difference."""
    reasons: list[Reason] = []
    if po.sku != quote.sku:
        reasons.append(Reason(code="sku_mismatch", text=f"SKU {po.sku} is not the quoted SKU {quote.sku}."))
    if po.quantity != quote.quantity:
        diff = po.quantity - quote.quantity
        reasons.append(
            Reason(
                code="quantity_mismatch",
                text=f"Quantity {po.quantity} differs from the quoted {quote.quantity} ({diff:+d}).",
            )
        )
    if po.unit_price != quote.unit_price:
        diff = po.unit_price - quote.unit_price
        percent = one_decimal(abs(diff) / quote.unit_price * 100)
        direction = "above" if diff > 0 else "below"
        reasons.append(
            Reason(
                code="price_mismatch",
                text=(
                    f"Unit price {format_inr(po.unit_price)} is {format_inr(abs(diff))} ({percent}%) "
                    f"{direction} the quoted {format_inr(quote.unit_price)}."
                ),
            )
        )
    return reasons
