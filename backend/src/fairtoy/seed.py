"""Catalogue import: parse and validate data/raw/*.csv, replace the catalogue through the repository, and report
what changed for flagged suppliers. Flags are never touched."""

import csv
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import Engine

from .db import make_sessionmaker, prepare
from .domain.catalogue import Catalogue
from .domain.exposure import compute_exposure
from .domain.flags import FlagState
from .repositories import CatalogueRepository, FlagRepository, OrphanedFlags

FILES = {
    "finishers": ["finisher_id", "finisher_name", "hq_country"],
    "suppliers": ["supplier_id", "supplier_name", "hq_country"],
    "factories": ["factory_id", "supplier_id", "factory_name", "address_line", "city", "country"],
    "parts": ["part_id", "part_name", "supplier_id", "factory_id", "unit_cost_usd"],
    "toys": ["toy_id", "toy_name", "finisher_id", "retail_price_usd", "units_per_year"],
    "bill_of_materials": ["toy_id", "part_id", "quantity"],
}


class SeedError(Exception):
    pass


Row = dict[str, str | None]


def _read(raw_dir: Path, name: str) -> list[Row]:
    """Rows with cells stripped (empty -> None) and a `_where` tag ("toys.csv line 12") for error messages."""
    path = raw_dir / f"{name}.csv"
    if not path.exists():
        raise SeedError(f"missing file {path}")
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        try:
            if reader.fieldnames != FILES[name]:
                raise SeedError(f"{path.name}: expected header {FILES[name]}, got {reader.fieldnames}")
            rows = []
            for raw in reader:
                where = f"{path.name} line {reader.line_num}"
                if None in raw:  # DictReader files surplus cells under the None key
                    raise SeedError(f"{where}: more cells than the {len(FILES[name])} columns in the header")
                row: Row = {k: (v.strip() or None) if v is not None else None for k, v in raw.items()}
                row["_where"] = where
                rows.append(row)
            return rows
        except UnicodeDecodeError:  # typically an Excel "CSV" saved as Windows-1252
            raise SeedError(f"{path.name}: not UTF-8 text; re-export it as 'CSV UTF-8'") from None
        except csv.Error as e:
            raise SeedError(f"{path.name} line {reader.line_num}: unreadable CSV ({e})") from None


def _text(r: Row, field: str) -> str:
    if r[field] is None:
        raise SeedError(f"{r['_where']}: {field} is empty")
    return r[field]  # type: ignore[return-value]


MAX_USD = Decimal(1_000_000)  # far above any toy or part price; keeps rounding and SQLite integers in range
MAX_COUNT = 10**9


def _cents(r: Row, field: str, *, positive: bool) -> int:
    """Dollar text -> integer cents, rounded half up."""
    raw = _text(r, field)
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise SeedError(f"{r['_where']}: {field} '{raw}' is not a number") from None
    if not value.is_finite() or value < 0 or (positive and value == 0):
        raise SeedError(f"{r['_where']}: {field} '{raw}' must be {'above' if positive else 'at least'} zero")
    if value > MAX_USD:
        raise SeedError(f"{r['_where']}: {field} '{raw}' is above {MAX_USD:,} USD")
    return int((value * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _count(r: Row, field: str, *, minimum: int) -> int:
    raw = _text(r, field)
    # isascii(): str.isdigit() also accepts e.g. "²", which int() rejects.
    if not (raw.isascii() and raw.isdigit()) or not minimum <= int(raw) <= MAX_COUNT:
        raise SeedError(f"{r['_where']}: {field} '{raw}' must be a whole number from {minimum} to {MAX_COUNT:,}")
    return int(raw)


def _dedupe(rows: list[Row], key: str, name_field: str, label: str) -> dict[str, str]:
    """part_id and toy_id repeat across rows; their names must agree."""
    names: dict[str, str] = {}
    for r in rows:
        if names.setdefault(_text(r, key), _text(r, name_field)) != r[name_field]:
            raise SeedError(f"{r['_where']}: {label} {r[key]} has a different name than on an earlier line")
    return names


def _unique(rows: list[Row], *keys: str) -> set:
    seen: set = set()
    for r in rows:
        k = tuple(_text(r, key) for key in keys)
        if k in seen:
            raise SeedError(f"{r['_where']}: duplicate {', '.join(keys)} {', '.join(k)}")
        seen.add(k)
    return seen


def _known(rows: list[Row], field: str, valid: set[str], what: str) -> None:
    for r in rows:
        if _text(r, field) not in valid:
            raise SeedError(f"{r['_where']}: {field} {r[field]} is not in {what}")


def read_csvs(raw_dir: Path) -> dict[str, list[dict]]:
    """Read and validate every CSV into rows per table. Raises SeedError naming the file and line; touches no database."""
    d = {name: _read(raw_dir, name) for name in FILES}
    # Keys and references, so a database constraint is never the first thing to notice bad input.
    finisher_ids = {k for (k,) in _unique(d["finishers"], "finisher_id")}
    supplier_ids = {k for (k,) in _unique(d["suppliers"], "supplier_id")}
    _unique(d["factories"], "factory_id")
    _known(d["factories"], "supplier_id", supplier_ids, "suppliers.csv")
    _unique(d["parts"], "part_id", "factory_id")
    _unique(d["toys"], "finisher_id", "toy_id")
    _known(d["toys"], "finisher_id", finisher_ids, "finishers.csv")
    _unique(d["bill_of_materials"], "toy_id", "part_id")
    _known(d["bill_of_materials"], "toy_id", {_text(r, "toy_id") for r in d["toys"]}, "toys.csv")
    _known(d["bill_of_materials"], "part_id", {_text(r, "part_id") for r in d["parts"]}, "parts.csv")
    factory_supplier = {_text(f, "factory_id"): _text(f, "supplier_id") for f in d["factories"]}
    for p in d["parts"]:
        # parts.supplier_id is redundant with factory.supplier_id: check it, then drop it.
        if factory_supplier.get(_text(p, "factory_id")) != _text(p, "supplier_id"):
            raise SeedError(f"{p['_where']}: factory {p['factory_id']} is not a factory of supplier {p['supplier_id']}")
    return {
        "finisher": [
            {"finisher_id": _text(r, "finisher_id"), "name": _text(r, "finisher_name"), "hq_country": _text(r, "hq_country")}
            for r in d["finishers"]
        ],
        "supplier": [
            {"supplier_id": _text(r, "supplier_id"), "name": _text(r, "supplier_name"), "hq_country": _text(r, "hq_country")}
            for r in d["suppliers"]
        ],
        "factory": [
            {
                "factory_id": _text(r, "factory_id"),
                "supplier_id": _text(r, "supplier_id"),
                "name": _text(r, "factory_name"),
                "address_line": r["address_line"],  # optional: 6 factories have no address (data-quality warning)
                "city": r["city"],
                "country": _text(r, "country"),
            }
            for r in d["factories"]
        ],
        "part": [
            {"part_id": k, "part_name": v} for k, v in _dedupe(d["parts"], "part_id", "part_name", "part").items()
        ],
        "part_source": [
            {"part_id": r["part_id"], "factory_id": r["factory_id"], "unit_cost_cents": _cents(r, "unit_cost_usd", positive=False)}
            for r in d["parts"]
        ],
        "toy": [{"toy_id": k, "name": v} for k, v in _dedupe(d["toys"], "toy_id", "toy_name", "toy").items()],
        "finisher_toy": [
            {
                "finisher_id": _text(r, "finisher_id"),
                "toy_id": r["toy_id"],
                "retail_price_cents": _cents(r, "retail_price_usd", positive=True),
                "units_per_year": _count(r, "units_per_year", minimum=0),
            }
            for r in d["toys"]
        ],
        "bom_line": [
            {"toy_id": _text(r, "toy_id"), "part_id": _text(r, "part_id"), "quantity": _count(r, "quantity", minimum=1)}
            for r in d["bill_of_materials"]
        ],
    }


@dataclass
class SeedReport:
    counts: dict[str, int]
    flag_notes: list[str]  # what changed for flagged suppliers' factories
    status_changes: list[tuple[str, str, str, str]]  # (finisher_id, toy_id, before, after) under the open flags

    def lines(self) -> list[str]:
        out = [", ".join(f"{k} {v}" for k, v in self.counts.items())]
        out += [f"flag: {n}" for n in self.flag_notes]
        if self.status_changes:
            out.append(f"{len(self.status_changes)} toy statuses changed under the open flags:")
            out += [f"  {f} {t}: {a} -> {b}" for f, t, a, b in self.status_changes]
        return out


def seed(engine: Engine, raw_dir: Path) -> SeedReport:
    """Replace the catalogue (flags survive) and report what the new catalogue changes for the open flags."""
    rows = read_csvs(raw_dir)  # validate everything before touching the database
    prepare(engine)
    open_session = make_sessionmaker(engine)
    with open_session() as db:
        catalogue = CatalogueRepository(db)
        before = None if catalogue.is_empty() else catalogue.load()
        try:
            catalogue.replace(rows)
        except OrphanedFlags:
            raise SeedError("suppliers.csv drops a supplier that has flags; restore it or run `fairtoy reset`") from None
    counts = {name: len(r) for name, r in rows.items()}
    if before is None:
        return SeedReport(counts, [], [])
    with open_session() as db:
        after = CatalogueRepository(db).load()
        state = FlagState.of(FlagRepository(db).open_flags())
    return SeedReport(counts, _flag_notes(state, after), _status_changes(state, before, after))


def _flag_notes(state: FlagState, after: Catalogue) -> list[str]:
    """Where each open flag's captured factories ended up, and which new factories a flagged supplier gained."""
    notes = []
    for sid, flag in sorted(state.flags.items()):
        for fac in flag.factory_ids:
            owner = after.factories[fac].supplier_id if fac in after.factories else None
            if owner is None:
                notes.append(f"{fac} (captured by the {sid} flag) is no longer in factories.csv")
            elif owner != sid:
                notes.append(f"{fac} moved from {sid} to {owner}; it stays flagged under the {sid} flag")
        for fac in after.factories_of(sid):
            if fac not in flag.factory_ids:
                notes.append(f"{sid} has a new factory {fac}; it is flagged through the supplier")
    return notes


def _status_changes(state: FlagState, before: Catalogue, after: Catalogue) -> list[tuple[str, str, str, str]]:
    old, new = compute_exposure(before.graph, state.flagged), compute_exposure(after.graph, state.flagged)
    return sorted((k[0], k[1], old[k].status, new[k].status) for k in old.keys() & new.keys() if old[k].status != new[k].status)


def is_empty(engine: Engine) -> bool:
    with make_sessionmaker(engine)() as db:
        return CatalogueRepository(db).is_empty()
