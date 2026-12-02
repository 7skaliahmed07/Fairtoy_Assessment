"""Pure exposure engine: (supply graph, flagged suppliers) -> status per offering. No DB code here."""

from dataclasses import dataclass
from typing import Literal

Status = Literal["CONFIRMED", "POSSIBLE", "CLEAR"]
SEVERITY: dict[str, int] = {"CLEAR": 0, "POSSIBLE": 1, "CONFIRMED": 2}

OfferingKey = tuple[str, str]  # (finisher_id, toy_id)


@dataclass(frozen=True, slots=True)
class Source:
    part_id: str
    supplier_id: str
    factory_id: str


@dataclass(frozen=True, slots=True)
class Offering:
    finisher_id: str
    toy_id: str
    retail_price_cents: int
    units_per_year: int

    @property
    def annual_revenue_cents(self) -> int:
        return self.retail_price_cents * self.units_per_year


@dataclass(frozen=True)
class Graph:
    """Static after seed."""

    offerings: dict[OfferingKey, Offering]
    bom: dict[str, tuple[tuple[str, int], ...]]  # toy_id (design) -> ((part_id, qty), ...) sorted by part_id
    sources: dict[str, tuple[Source, ...]]  # part_id -> all sources


@dataclass(frozen=True)
class Flagged:
    """What the active flags cover.

    A flag names a supplier, and also records the factories that supplier had when it was flagged. A source
    is flagged if its supplier is flagged OR its factory was captured: a factory that is later moved to
    another supplier id stays flagged, so a catalogue change can't silently clear toys.
    """

    suppliers: frozenset[str] = frozenset()
    factories: frozenset[str] = frozenset()

    def covers(self, s: Source) -> bool:
        return s.supplier_id in self.suppliers or s.factory_id in self.factories

    def __or__(self, other: "Flagged") -> "Flagged":
        return Flagged(self.suppliers | other.suppliers, self.factories | other.factories)


def as_flagged(flagged: "Flagged | frozenset[str]") -> Flagged:
    return flagged if isinstance(flagged, Flagged) else Flagged(suppliers=frozenset(flagged))


@dataclass(frozen=True, slots=True)
class Hit:
    """One affected BOM line."""

    part_id: str
    quantity: int
    status: Status  # CONFIRMED: every source flagged; POSSIBLE: some
    flagged_sources: tuple[Source, ...]


@dataclass(frozen=True, slots=True)
class ToyExposure:
    status: Status
    hits: tuple[Hit, ...]


def line_status(sources: tuple[Source, ...], flagged: Flagged | frozenset[str]) -> Status:
    f = as_flagged(flagged)
    k = sum(f.covers(s) for s in sources)
    if k == 0:
        return "CLEAR"
    return "CONFIRMED" if k == len(sources) else "POSSIBLE"


def compute_exposure(graph: Graph, flagged: Flagged | frozenset[str]) -> dict[OfferingKey, ToyExposure]:
    f = as_flagged(flagged)
    # 1. per part, once: O(part sources)
    part_hits: dict[str, tuple[Status, tuple[Source, ...]]] = {}
    for part_id, srcs in graph.sources.items():
        st = line_status(srcs, f)
        if st != "CLEAR":
            part_hits[part_id] = (st, tuple(s for s in srcs if f.covers(s)))
    # 2. per design: O(BOM lines). Offerings of one design share the result.
    by_design: dict[str, ToyExposure] = {}
    for toy_id, lines in graph.bom.items():
        hits = tuple(Hit(p, q, *part_hits[p]) for p, q in lines if p in part_hits)
        status: Status = max((h.status for h in hits), key=SEVERITY.__getitem__, default="CLEAR")
        by_design[toy_id] = ToyExposure(status, hits)
    # 3. fan out to offerings: O(offerings)
    clear = ToyExposure("CLEAR", ())
    return {key: by_design.get(o.toy_id, clear) for key, o in graph.offerings.items()}
