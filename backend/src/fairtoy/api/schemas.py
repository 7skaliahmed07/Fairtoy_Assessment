"""API models. Class names are the OpenAPI schema names the frontend types are generated from."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

Status = Literal["CONFIRMED", "POSSIBLE", "CLEAR"]
NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class Finisher(BaseModel):
    finisher_id: str
    finisher_name: str
    hq_country: str
    toy_count: int


FlagStatus = Literal["reported", "verified", "cleared"]


class FlagOut(BaseModel):
    """reported -> verified (a second finisher) -> cleared (requested by one finisher, confirmed by another)."""

    id: int
    supplier_id: str
    status: FlagStatus
    reason: str
    flagged_by_finisher_id: str | None
    flagged_at: datetime
    related_to_supplier_id: str | None  # flagged together with this sister company
    factory_ids: list[str]  # factories captured at report time; they stay flagged if they change owner
    verified_by_finisher_id: str | None
    verified_at: datetime | None
    verification_note: str | None
    clear_requested_by_finisher_id: str | None  # set while a clearance waits for a second finisher
    clear_requested_at: datetime | None
    clear_request_note: str | None
    cleared_by_finisher_id: str | None
    cleared_at: datetime | None
    clear_note: str | None


class FlagCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: NonBlank
    flagged_by_finisher_id: str  # the reporting finisher; it alone may retract the report while unverified
    also_flag: list[str] = []  # sister companies to flag in the same transaction


class FlagResult(BaseModel):
    flags: list[FlagOut]  # the requested supplier first, then any sister companies


class FlagVerify(BaseModel):
    model_config = ConfigDict(extra="forbid")
    finisher_id: str  # must differ from the reporter
    note: NonBlank


class FlagClear(BaseModel):
    model_config = ConfigDict(extra="forbid")
    finisher_id: str
    clear_note: NonBlank


class StatusBucket(BaseModel):
    toys: int
    units_per_year: int
    annual_revenue_cents: int


class FlaggedSupplierImpact(BaseModel):
    supplier_id: str
    supplier_name: str
    flag: FlagOut
    confirmed_toys: int  # toys with a CONFIRMED line that has a flagged source from this supplier
    possible_toys: int  # toys affected through this supplier, none CONFIRMED through it


class ExposureSummary(BaseModel):
    finisher_id: str
    toy_count: int
    total_annual_revenue_cents: int
    flagged_supplier_count: int  # global count of active flags
    by_status: dict[Status, StatusBucket]  # always all 3 keys
    flagged_suppliers: list[FlaggedSupplierImpact]  # every active flag, confirmed_toys desc


class ToyRow(BaseModel):
    finisher_id: str
    toy_id: str
    toy_name: str
    retail_price_cents: int
    units_per_year: int
    annual_revenue_cents: int
    part_count: int
    affected_part_count: int
    status: Status
    flagged_supplier_ids: list[str]
    shared_with_finisher_ids: list[str]  # other finishers selling the same toy_id (same BOM)


class Source(BaseModel):
    supplier_id: str
    supplier_name: str
    factory_id: str
    factory_name: str
    address_line: str | None
    city: str | None
    country: str
    unit_cost_cents: int  # as supplied; never aggregated (D7)
    flagged: bool
    flag_id: int | None
    flag_supplier_id: str | None  # the flagged supplier this source counts against
    flagged_via: Literal["supplier", "factory"] | None  # factory: captured under an earlier owner


class BomLine(BaseModel):
    part_id: str
    part_name: str
    quantity: int
    status: Status
    sources: list[Source]  # all sources, flagged first


class ToyDetail(ToyRow):
    bom: list[BomLine]  # CONFIRMED, POSSIBLE, CLEAR, then part_id


class Factory(BaseModel):
    factory_id: str
    factory_name: str
    address_line: str | None
    city: str | None
    country: str


class SourceRef(BaseModel):
    supplier_id: str
    supplier_name: str
    factory_id: str


class SupplierPart(BaseModel):
    part_id: str
    part_name: str
    factory_id: str
    unit_cost_cents: int
    other_sources: list[SourceRef]  # [] = single-sourced: flagging makes it CONFIRMED


class SupplierToy(BaseModel):
    toy_id: str
    toy_name: str
    status: Status  # the toy's OVERALL status; never tally it per supplier (use ExposureSummary)
    via_part_ids: list[str]


class SupplierRow(BaseModel):
    supplier_id: str
    supplier_name: str
    hq_country: str
    factory_count: int
    part_count: int
    finisher_toy_count: int  # this finisher's toys whose BOM uses any of its parts
    active_flag: FlagOut | None
    related_supplier_ids: list[str]  # probable sister companies (same name apart from the last word)


class RelatedSupplier(BaseModel):
    supplier_id: str
    supplier_name: str
    flag_status: FlagStatus | None  # None = not flagged
    finisher_toy_count: int


class SupplierDetail(SupplierRow):
    related: list[RelatedSupplier]
    factories: list[Factory]
    parts: list[SupplierPart]
    toys: list[SupplierToy]
    flags: list[FlagOut]  # history, newest first


class ToyChange(BaseModel):
    toy_id: str
    toy_name: str
    from_status: Status
    to_status: Status
    annual_revenue_cents: int


class FinisherImpact(BaseModel):
    finisher_id: str
    finisher_name: str
    newly_confirmed: int
    newly_possible: int


class FlagPreview(BaseModel):
    finisher_id: str
    supplier_id: str
    also: list[str]  # sister companies included in the preview
    before: dict[Status, StatusBucket]
    after: dict[Status, StatusBucket]
    changed_toys: list[ToyChange]
    other_finishers: list[FinisherImpact]  # every other catalogue the flag changes


class ToyRef(BaseModel):
    toy_id: str
    toy_name: str
    status: Status
    annual_revenue_cents: int


class Alternative(BaseModel):
    """An unflagged supplier that could replace a flagged source."""

    supplier_id: str
    supplier_name: str
    match: Literal["same_part", "same_type"]  # same_part: already a source of this part_id; same_type: makes a part with the same name
    part_id: str  # the part it makes (differs from the flagged one when match == "same_type")
    factory_id: str
    country: str
    unit_cost_cents: int  # as supplied (D7)
    your_toys: int  # this finisher's toys already using the supplier: an existing relationship


class PartSourcing(BaseModel):
    """One affected part, seen from the finisher's side."""

    part_id: str
    part_name: str
    flagged_sources: list[SourceRef]
    clean_sources: list[SourceRef]  # [] = no unflagged source on record: a new supplier is needed
    toys: list[ToyRef]  # this finisher's toys that depend on the part (revenue desc)
    excluded_related: list[str]  # sister companies of a flagged supplier, left out of the alternatives
    annual_revenue_cents: int  # sum over those toys
    unit_cost_cents: int  # cheapest flagged source, for comparing alternatives
    alternatives: list[Alternative]  # re-source list only ([] for verify): same_part first, then suppliers you already use, then closest cost


class RelatedRisk(BaseModel):
    """An unflagged sister company of a flagged supplier that this finisher still buys from."""

    supplier_id: str
    supplier_name: str
    related_to_supplier_ids: list[str]  # every flagged sister company (one row per unflagged supplier)
    related_to_supplier_names: list[str]
    your_toys: int


class ActionPlan(BaseModel):
    """What the finisher must decide now (04 D29)."""

    finisher_id: str
    toy_count: int
    orders_blocked: bool  # any CONFIRMED toy: retailers halt all of this finisher's orders
    recall: list[ToyRow]  # step 1: CONFIRMED toys, revenue desc
    verify: list[PartSourcing]  # step 2: parts behind POSSIBLE toys; one check resolves every toy listed
    resource: list[PartSourcing]  # step 3: every affected part; switch to a clean source or find a new one
    unaffected: StatusBucket  # CLEAR toys carry on
    related_risks: list[RelatedRisk]


class NoticeFlag(BaseModel):
    supplier_name: str
    status: FlagStatus
    since: datetime


class NoticeToy(BaseModel):
    toy_id: str
    toy_name: str
    units_per_year: int
    parts_to_check: list[str]  # hold list only: the parts whose purchase records settle it


class RetailerNotice(BaseModel):
    """What to send retailers: the recall list, the toys on hold pending a check, and what is unaffected."""

    finisher_id: str
    finisher_name: str
    orders_blocked: bool
    flags: list[NoticeFlag]
    recall: list[NoticeToy]
    hold: list[NoticeToy]
    unaffected_toys: int
    toy_count: int
    text: str  # plain-text notice, ready to paste into an email


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any = None


class ErrorResponse(BaseModel):
    error: ErrorBody
