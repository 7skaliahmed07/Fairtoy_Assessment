"""Plain records the repositories hand to the services. No ORM objects cross that boundary."""

from dataclasses import dataclass
from datetime import datetime

OPEN_STATUSES = ("reported", "verified")  # both count for exposure: retailers act on a credible report


@dataclass(frozen=True, slots=True)
class FinisherRec:
    finisher_id: str
    name: str
    hq_country: str


@dataclass(frozen=True, slots=True)
class SupplierRec:
    supplier_id: str
    name: str
    hq_country: str


@dataclass(frozen=True, slots=True)
class FactoryRec:
    factory_id: str
    supplier_id: str
    name: str
    address_line: str | None
    city: str | None
    country: str


@dataclass(frozen=True, slots=True)
class FlagRec:
    id: int
    supplier_id: str
    status: str  # reported | verified | cleared
    reason: str
    flagged_by_finisher_id: str | None
    flagged_at: datetime
    related_to_supplier_id: str | None
    factory_ids: tuple[str, ...]  # factories captured when reported
    verified_by_finisher_id: str | None
    verified_at: datetime | None
    verification_note: str | None
    clear_requested_by_finisher_id: str | None
    clear_requested_at: datetime | None
    clear_request_note: str | None
    cleared_by_finisher_id: str | None
    cleared_at: datetime | None
    clear_note: str | None


@dataclass(frozen=True, slots=True)
class NewFlag:
    supplier_id: str
    reason: str
    flagged_by_finisher_id: str
    related_to_supplier_id: str | None
    factory_ids: tuple[str, ...]
