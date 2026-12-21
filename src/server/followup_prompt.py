import re

from ..logic.compare import LOW_CONFIDENCE_THRESHOLD, compare_to_quote, is_low_confidence_scan
from ..logic.formatting import format_confidence
from ..logic.models import PoDelivery, Quote
from ..logic.rules import ClearanceRule

SYSTEM_INSTRUCTION = """\
You write short internal follow-up notes for an order-desk operator at a distributor.
The operator is reviewing a buyer's purchase order (PO) against the approved quote, and this PO did not qualify for auto-clear.

Write the note for the operator, not for the buyer.
- Use only the facts provided. Use the exact values (SKU, quantity, ₹ prices, confidence). Do not invent names, dates, policies or causes.
- Plain text only: no markdown, no bold, no headings. At most 110 words.
- Use exactly this layout:
<one sentence on why this PO needs review>
Check:
- <check item>
(1 to 3 check items)
Next step: <one or two sentences>
- If the PO is a scan with LOW price confidence, the first check must be to compare the unit price with the original scanned document, and the next step must say to finish that check before contacting the buyer, because the mismatch may be an extraction error rather than the buyer's.
- If the PO is a scan with high confidence, still include checking the original document, because scans can be misread even at high confidence.
- If the SKU differs, check whether it is a substitute or an error.
- When a mismatch is confirmed, the next step is to contact the buyer to confirm the change or ask for a corrected PO. Never suggest accepting a mismatch silently."""


def build_followup_prompt(po: PoDelivery, quote: Quote, rule: ClearanceRule) -> str:
    recommendation = rule.recommend(po, quote)
    confidence = format_confidence(po.price_confidence)
    if po.source == "scan":
        level = "LOW" if is_low_confidence_scan(po) else "high"
        confidence += f" ({level}; low means below {LOW_CONFIDENCE_THRESHOLD})"

    return "\n".join(
        [
            f"PO: {po.po_id} (version {po.version})",
            f"Source: {'scanned document (fields extracted by OCR)' if po.source == 'scan' else 'digital order'}",
            f"Unit price extraction confidence: {confidence}",
            f"Fields, PO vs approved quote {quote.quote_id}:",
            *(
                f"- {c.label}: PO {c.po_display} vs quote {c.quote_display} ({'match' if c.match else 'MISMATCH'})"
                for c in compare_to_quote(po, quote)
            ),
            f"Rule result ({rule.id}, {rule.name}): {recommendation.label}",
            "Reasons:",
            *(f"- {r.text}" for r in recommendation.reasons),
            "",
            "Write the follow-up note.",
        ]
    )


def tidy_draft(text: str) -> str:
    """Light clean-up so the note reads well in a plain textarea."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"^#+[ \t]*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^[ \t]*[*•][ \t]+", "- ", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:1500]
