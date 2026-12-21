import re
from pathlib import Path

from ..logic.compare import LOW_CONFIDENCE_THRESHOLD, compare_to_quote, is_low_confidence_scan
from ..logic.formatting import format_confidence
from ..logic.models import PoDelivery, Quote
from ..logic.rules import ClearanceRule

# The prompt text lives in plain-text files so it can be edited without touching code.
PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8").strip()


# Read once at startup, so a missing or renamed file fails loudly instead of on the first draft.
SYSTEM_INSTRUCTION = load_prompt("followup_system.txt")
USER_TEMPLATE = load_prompt("followup_user.txt")


def build_followup_prompt(po: PoDelivery, quote: Quote, rule: ClearanceRule) -> str:
    recommendation = rule.recommend(po, quote)
    confidence = format_confidence(po.price_confidence)
    if po.source == "scan":
        level = "LOW" if is_low_confidence_scan(po) else "high"
        confidence += f" ({level}; low means below {LOW_CONFIDENCE_THRESHOLD})"

    return USER_TEMPLATE.format(
        po_id=po.po_id,
        version=po.version,
        source="scanned document (fields extracted by OCR)" if po.source == "scan" else "digital order",
        confidence=confidence,
        quote_id=quote.quote_id,
        field_lines="\n".join(
            f"- {c.label}: PO {c.po_display} vs quote {c.quote_display} ({'match' if c.match else 'MISMATCH'})"
            for c in compare_to_quote(po, quote)
        ),
        rule_id=rule.id,
        rule_name=rule.name,
        recommendation=recommendation.label,
        reason_lines="\n".join(f"- {r.text}" for r in recommendation.reasons),
    )


def tidy_draft(text: str) -> str:
    """Light clean-up so the note reads well in a plain textarea."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"^#+[ \t]*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^[ \t]*[*•][ \t]+", "- ", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:1500]
