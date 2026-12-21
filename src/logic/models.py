"""Shared data types. Python code uses snake_case; JSON (fixtures and the API) uses camelCase."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt
from pydantic.alias_generators import to_camel

Source = Literal["digital", "scan"]
VerifiedOutcome = Literal["clear", "review"]
Decision = Literal["auto_clear", "review"]
RuleId = Literal["R1", "R2"]

PoId = Annotated[str, Field(pattern=r"^PO-[0-9]{3}$")]
Version = Annotated[StrictInt, Field(ge=1, le=999)]


class Model(BaseModel):
    """Immutable, so the version-handling functions can never change a state in place."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True, extra="forbid")


class Quote(Model):
    quote_id: str
    sku: str
    quantity: int
    unit_price: int | float
    currency: Literal["INR"]


class PoFields(Model):
    """The comparable content of a version (what the buyer sent), without delivery metadata."""

    source: Source
    sku: str
    quantity: Annotated[StrictInt, Field(ge=0)]
    # Unit price as extracted from the buyer's document.
    unit_price: Annotated[StrictInt | StrictFloat, Field(ge=0)]
    # Extractor's confidence in unit_price, 0..1.
    price_confidence: Annotated[float, Field(ge=0, le=1)]


class PoDelivery(PoFields):
    """One delivered version of a purchase order (single line item)."""

    delivery_id: str
    po_id: PoId
    version: Version


class FieldCheck(Model):
    field: Literal["sku", "quantity", "unitPrice"]
    label: str
    po_display: str
    quote_display: str
    match: bool


class Reason(Model):
    code: Literal["all_match", "sku_mismatch", "quantity_mismatch", "price_mismatch", "scanned_source"]
    text: str


class Recommendation(Model):
    rule_id: RuleId
    decision: Decision
    label: Literal["Eligible for auto-clear", "Needs review"]
    reasons: list[Reason]
