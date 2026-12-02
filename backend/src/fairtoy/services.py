"""Business logic. No database code: data comes from the repositories as plain records, and the static catalogue
is cached per catalogue_version (a seed bumps it). Flags are read fresh on every request and fed to the pure engine."""

import threading
from collections import defaultdict
from dataclasses import asdict
from datetime import UTC, datetime

from .api import schemas as s
from .api.errors import ApiError, not_found
from .domain.catalogue import Catalogue
from .domain.exposure import SEVERITY, Flagged, Offering, OfferingKey, Source, ToyExposure, compute_exposure, line_status
from .domain.flags import FlagState
from .domain.records import FinisherRec, FlagRec, NewFlag, SupplierRec
from .repositories import CatalogueRepository, FlagChanged, FlagRepository, OpenFlagExists

STATUSES: tuple[s.Status, ...] = ("CONFIRMED", "POSSIBLE", "CLEAR")


class CatalogueCache:
    """One catalogue per process, reloaded when a seed has bumped catalogue_version (one indexed read per request)."""

    def __init__(self, initial: Catalogue):
        self.lock = threading.Lock()
        self.current = initial

    def get(self, repo: CatalogueRepository) -> Catalogue:
        if repo.version() != self.current.version:
            with self.lock:
                if repo.version() != self.current.version:
                    self.current = repo.load()
        return self.current


class Service:
    def __init__(self, cat: Catalogue, flags: FlagRepository):
        self.cat, self.flags = cat, flags
        self._state: FlagState | None = None

    # ---- helpers -------------------------------------------------------------
    @property
    def state(self) -> FlagState:
        if self._state is None:
            self._state = FlagState.of(self.flags.open_flags())
        return self._state

    def finisher(self, fid: str) -> FinisherRec:
        if fid not in self.cat.finishers:
            raise not_found("finisher", fid)
        return self.cat.finishers[fid]

    def supplier(self, sid: str) -> SupplierRec:
        if sid not in self.cat.suppliers:
            raise not_found("supplier", sid)
        return self.cat.suppliers[sid]

    def offerings(self, fid: str) -> list[Offering]:
        return [o for (f, _), o in self.cat.graph.offerings.items() if f == fid]

    def exposure(self, flagged: Flagged | None = None) -> dict[OfferingKey, ToyExposure]:
        return compute_exposure(self.cat.graph, self.state.flagged if flagged is None else flagged)

    @staticmethod
    def flag_out(f: FlagRec) -> s.FlagOut:
        return s.FlagOut.model_validate({**asdict(f), "factory_ids": list(f.factory_ids)})

    def _buckets(self, offerings: list[Offering], exp) -> dict[s.Status, s.StatusBucket]:
        b = {st: s.StatusBucket(toys=0, units_per_year=0, annual_revenue_cents=0) for st in STATUSES}
        for o in offerings:
            x = b[exp[(o.finisher_id, o.toy_id)].status]
            x.toys += 1
            x.units_per_year += o.units_per_year
            x.annual_revenue_cents += o.annual_revenue_cents
        return b

    def _toy_row(self, o: Offering, e: ToyExposure) -> dict:
        return dict(
            finisher_id=o.finisher_id, toy_id=o.toy_id, toy_name=self.cat.toy_names[o.toy_id],
            retail_price_cents=o.retail_price_cents, units_per_year=o.units_per_year,
            annual_revenue_cents=o.annual_revenue_cents, part_count=len(self.cat.graph.bom.get(o.toy_id, ())),
            affected_part_count=len(e.hits), status=e.status,
            flagged_supplier_ids=sorted({self.state.flag_supplier_of(src) for h in e.hits for src in h.flagged_sources}),
            shared_with_finisher_ids=[f for f in self.cat.finishers_by_design[o.toy_id] if f != o.finisher_id],
        )

    @staticmethod
    def _order(rows: list[dict]) -> list[dict]:
        return sorted(rows, key=lambda r: (-SEVERITY[r["status"]], -r["annual_revenue_cents"], r["toy_id"]))

    def _rows(self, fid: str) -> list[dict]:
        exp = self.exposure()
        return self._order([self._toy_row(o, exp[(o.finisher_id, o.toy_id)]) for o in self.offerings(fid)])

    def _finisher_toy_count(self, sid: str, fid: str) -> int:
        designs = self.cat.designs_by_supplier.get(sid, set())
        return sum(o.toy_id in designs for o in self.offerings(fid))

    # ---- reads ---------------------------------------------------------------
    def list_finishers(self) -> list[s.Finisher]:
        counts: dict[str, int] = defaultdict(int)
        for f, _ in self.cat.graph.offerings:
            counts[f] += 1
        return [s.Finisher(finisher_id=f.finisher_id, finisher_name=f.name, hq_country=f.hq_country, toy_count=counts[f.finisher_id])
                for f in sorted(self.cat.finishers.values(), key=lambda f: f.finisher_id)]

    def summary(self, fid: str) -> s.ExposureSummary:
        self.finisher(fid)
        exp = self.exposure()
        offerings = self.offerings(fid)
        confirmed, possible = defaultdict(set), defaultdict(set)
        for o in offerings:
            for h in exp[(o.finisher_id, o.toy_id)].hits:
                for src in h.flagged_sources:
                    (confirmed if h.status == "CONFIRMED" else possible)[self.state.flag_supplier_of(src)].add(o.toy_id)
        impacts = [
            s.FlaggedSupplierImpact(
                supplier_id=sid, supplier_name=self.cat.suppliers[sid].name, flag=self.flag_out(f),
                confirmed_toys=len(confirmed[sid]), possible_toys=len(possible[sid] - confirmed[sid]),
            )
            for sid, f in self.state.flags.items()
        ]
        impacts.sort(key=lambda i: (-i.confirmed_toys, -i.possible_toys, i.supplier_name))
        return s.ExposureSummary(
            finisher_id=fid, toy_count=len(offerings),
            total_annual_revenue_cents=sum(o.annual_revenue_cents for o in offerings),
            flagged_supplier_count=len(self.state.flags), by_status=self._buckets(offerings, exp), flagged_suppliers=impacts,
        )

    def list_toys(self, fid: str) -> list[dict]:
        self.finisher(fid)
        return self._rows(fid)

    def toy_detail(self, fid: str, toy_id: str) -> dict:
        self.finisher(fid)
        o = self.cat.graph.offerings.get((fid, toy_id))
        if o is None:
            raise not_found("toy", toy_id)
        flagged = self.state.flagged
        e = self.exposure()[(fid, toy_id)]  # every offering has an entry (engine fans out to all)
        bom = []
        for part_id, qty in self.cat.graph.bom.get(toy_id, ()):
            srcs = self.cat.graph.sources[part_id]
            sources = []
            for src in sorted(srcs, key=lambda x: (not flagged.covers(x), x.supplier_id)):
                fac = self.cat.factories[src.factory_id]
                flag_sid = self.state.flag_supplier_of(src)
                flag = self.state.flags.get(flag_sid) if flag_sid else None
                sources.append(s.Source(
                    supplier_id=src.supplier_id, supplier_name=self.cat.suppliers[src.supplier_id].name,
                    factory_id=fac.factory_id, factory_name=fac.name, address_line=fac.address_line, city=fac.city,
                    country=fac.country, unit_cost_cents=self.cat.unit_cost[(part_id, src.factory_id)],
                    flagged=flag is not None, flag_id=flag.id if flag else None, flag_supplier_id=flag_sid,
                    flagged_via=None if flag is None else "supplier" if flag_sid == src.supplier_id else "factory",
                ))
            bom.append(s.BomLine(part_id=part_id, part_name=self.cat.part_names[part_id], quantity=qty,
                                 status=line_status(srcs, flagged), sources=sources))
        bom.sort(key=lambda l: (-SEVERITY[l.status], l.part_id))
        return {**self._toy_row(o, e), "bom": bom}

    def _supplier_row(self, sup: SupplierRec, fid: str) -> dict:
        active = self.state.flags.get(sup.supplier_id)
        return dict(
            supplier_id=sup.supplier_id, supplier_name=sup.name, hq_country=sup.hq_country,
            factory_count=len(self.cat.factories_of(sup.supplier_id)),
            part_count=len({p for p, srcs in self.cat.graph.sources.items() if any(x.supplier_id == sup.supplier_id for x in srcs)}),
            finisher_toy_count=self._finisher_toy_count(sup.supplier_id, fid),
            active_flag=self.flag_out(active) if active else None,
            related_supplier_ids=list(self.cat.related(sup.supplier_id)),
        )

    def list_suppliers(self, fid: str) -> list[dict]:
        self.finisher(fid)
        return [self._supplier_row(x, fid) for x in sorted(self.cat.suppliers.values(), key=lambda x: x.name)]

    def supplier_detail(self, fid: str, sid: str) -> dict:
        self.finisher(fid)
        sup = self.supplier(sid)
        parts = []
        for part_id, srcs in sorted(self.cat.graph.sources.items()):
            for src in srcs:
                if src.supplier_id != sid:
                    continue
                others = [s.SourceRef(supplier_id=x.supplier_id, supplier_name=self.cat.suppliers[x.supplier_id].name, factory_id=x.factory_id)
                          for x in srcs if x.supplier_id != sid]
                parts.append(s.SupplierPart(part_id=part_id, part_name=self.cat.part_names[part_id], factory_id=src.factory_id,
                                            unit_cost_cents=self.cat.unit_cost[(part_id, src.factory_id)], other_sources=others))
        my_parts = {p.part_id for p in parts}
        toys = []
        for row in self._rows(fid):
            via = [p for p, _ in self.cat.graph.bom.get(row["toy_id"], ()) if p in my_parts]
            if via:
                toys.append(s.SupplierToy(toy_id=row["toy_id"], toy_name=row["toy_name"], status=row["status"], via_part_ids=via))
        history = self.flags.history(sid)
        factories = [s.Factory(factory_id=f.factory_id, factory_name=f.name, address_line=f.address_line, city=f.city, country=f.country)
                     for f in sorted(self.cat.factories.values(), key=lambda f: f.factory_id) if f.supplier_id == sid]
        related = [
            s.RelatedSupplier(supplier_id=r, supplier_name=self.cat.suppliers[r].name,
                              flag_status=self.state.flags[r].status if r in self.state.flags else None,
                              finisher_toy_count=self._finisher_toy_count(r, fid))
            for r in self.cat.related(sid)
        ]
        return {**self._supplier_row(sup, fid), "related": related, "factories": factories, "parts": parts, "toys": toys,
                "flags": [self.flag_out(f) for f in history]}

    def _check_related(self, sid: str, also: list[str]) -> list[str]:
        related = set(self.cat.related(sid))
        unrelated = [x for x in also if x not in related]
        if unrelated:
            raise ApiError(422, "NOT_RELATED", f"{', '.join(unrelated)} not a sister company of {sid}")
        return sorted(set(also))

    def flag_preview(self, fid: str, sid: str, also: list[str]) -> s.FlagPreview:
        self.finisher(fid)
        self.supplier(sid)
        also = self._check_related(sid, also)
        current = self.state.flagged
        before = self.exposure(current)
        after = self.exposure(current | Flagged(suppliers=frozenset([sid, *also])))
        offerings = self.offerings(fid)
        changed = [
            s.ToyChange(toy_id=o.toy_id, toy_name=self.cat.toy_names[o.toy_id], from_status=before[k].status,
                        to_status=after[k].status, annual_revenue_cents=o.annual_revenue_cents)
            for o in offerings if before[k := (o.finisher_id, o.toy_id)].status != after[k].status
        ]
        changed.sort(key=lambda c: (-SEVERITY[c.to_status], -c.annual_revenue_cents, c.toy_id))
        others: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # finisher -> [newly confirmed, newly possible]
        for k, e in after.items():
            if k[0] != fid and e.status != before[k].status:
                others[k[0]][0 if e.status == "CONFIRMED" else 1] += 1
        other_finishers = [
            s.FinisherImpact(finisher_id=f, finisher_name=self.cat.finishers[f].name, newly_confirmed=c, newly_possible=p)
            for f, (c, p) in sorted(others.items())
        ]
        return s.FlagPreview(finisher_id=fid, supplier_id=sid, also=also, before=self._buckets(offerings, before),
                             after=self._buckets(offerings, after), changed_toys=changed, other_finishers=other_finishers)

    def action_plan(self, fid: str) -> s.ActionPlan:
        self.finisher(fid)
        state = self.state
        flagged = state.flagged
        exp = self.exposure()
        offerings = self.offerings(fid)
        rows = self._order([self._toy_row(o, exp[(o.finisher_id, o.toy_id)]) for o in offerings])
        by_toy = {r["toy_id"]: r for r in rows}
        verify: dict[str, set[str]] = defaultdict(set)  # part -> POSSIBLE toys hinging on it
        affected: dict[str, set[str]] = defaultdict(set)  # part -> any affected toy
        for o in offerings:
            e = exp[(o.finisher_id, o.toy_id)]
            for h in e.hits:
                affected[h.part_id].add(o.toy_id)
                if e.status == "POSSIBLE" and h.status == "POSSIBLE":
                    verify[h.part_id].add(o.toy_id)

        def ref(x: Source) -> s.SourceRef:
            return s.SourceRef(supplier_id=x.supplier_id, supplier_name=self.cat.suppliers[x.supplier_id].name, factory_id=x.factory_id)

        offering_designs = {o.toy_id for o in offerings}
        your_toys = {sid: len(designs & offering_designs) for sid, designs in self.cat.designs_by_supplier.items()}
        by_type: dict[str, list[Source]] = defaultdict(list)  # part name -> every source of any part with that name
        for pid, srcs in self.cat.graph.sources.items():
            by_type[self.cat.part_names[pid]].extend(srcs)
        # Sister companies of a flagged supplier are not a way out of a child-labour finding.
        siblings = {r for sid in state.flags for r in self.cat.related(sid)} - set(state.flags)

        def alternatives(part_id: str, flagged_cost: int) -> list[s.Alternative]:
            best: dict[str, s.Alternative] = {}  # one entry per supplier: its closest-cost offer
            for x in by_type[self.cat.part_names[part_id]]:
                if flagged.covers(x) or x.supplier_id in siblings:
                    continue
                cost = self.cat.unit_cost[(x.part_id, x.factory_id)]
                alt = s.Alternative(
                    supplier_id=x.supplier_id, supplier_name=self.cat.suppliers[x.supplier_id].name,
                    match="same_part" if x.part_id == part_id else "same_type", part_id=x.part_id,
                    factory_id=x.factory_id, country=self.cat.factories[x.factory_id].country,
                    unit_cost_cents=cost, your_toys=your_toys.get(x.supplier_id, 0),
                )
                prev = best.get(x.supplier_id)
                if prev is None or (alt.match, abs(cost - flagged_cost)) < (prev.match, abs(prev.unit_cost_cents - flagged_cost)):
                    best[x.supplier_id] = alt  # "same_part" < "same_type", so an exact source always wins
            return sorted(best.values(), key=lambda a: (a.match != "same_part", a.your_toys == 0,
                                                        abs(a.unit_cost_cents - flagged_cost), a.supplier_name))

        def excluded(part_id: str) -> list[str]:
            makers = {x.supplier_id for x in by_type[self.cat.part_names[part_id]]}
            return sorted(self.cat.suppliers[x].name for x in makers & siblings)

        def sourcing(groups: dict[str, set[str]], suggest: bool) -> list[s.PartSourcing]:
            out = []
            for part_id, toy_ids in groups.items():
                srcs = self.cat.graph.sources[part_id]
                flagged_cost = min(self.cat.unit_cost[(part_id, x.factory_id)] for x in srcs if flagged.covers(x))
                toys = sorted((by_toy[t] for t in toy_ids), key=lambda r: -r["annual_revenue_cents"])
                out.append(s.PartSourcing(
                    part_id=part_id, part_name=self.cat.part_names[part_id],
                    flagged_sources=[ref(x) for x in srcs if flagged.covers(x)],
                    clean_sources=[ref(x) for x in srcs if not flagged.covers(x)],
                    toys=[s.ToyRef(toy_id=r["toy_id"], toy_name=r["toy_name"], status=r["status"],
                                   annual_revenue_cents=r["annual_revenue_cents"]) for r in toys],
                    annual_revenue_cents=sum(r["annual_revenue_cents"] for r in toys),
                    unit_cost_cents=flagged_cost, alternatives=alternatives(part_id, flagged_cost) if suggest else [],
                    excluded_related=excluded(part_id) if suggest else [],
                ))
            return sorted(out, key=lambda p: (-len(p.toys), -p.annual_revenue_cents, p.part_id))

        flagged_siblings: dict[str, list[str]] = defaultdict(list)  # unflagged supplier -> its flagged sister companies
        for sid in sorted(state.flags):
            for r in self.cat.related(sid):
                if r not in state.flags:
                    flagged_siblings[r].append(sid)
        risks = [
            s.RelatedRisk(supplier_id=r, supplier_name=self.cat.suppliers[r].name, related_to_supplier_ids=sids,
                          related_to_supplier_names=[self.cat.suppliers[x].name for x in sids], your_toys=n)
            for r, sids in flagged_siblings.items() if (n := self._finisher_toy_count(r, fid)) > 0
        ]
        risks.sort(key=lambda x: (-x.your_toys, x.supplier_name))
        recall = [r for r in rows if r["status"] == "CONFIRMED"]
        return s.ActionPlan(
            finisher_id=fid, toy_count=len(offerings), orders_blocked=bool(recall), recall=recall,
            verify=sourcing(verify, suggest=False), resource=sourcing(affected, suggest=True),
            unaffected=self._buckets(offerings, exp)["CLEAR"], related_risks=risks,
        )

    def retailer_notice(self, fid: str) -> s.RetailerNotice:
        plan = self.action_plan(fid)
        name = self.cat.finishers[fid].name
        hold_parts: dict[str, list[str]] = defaultdict(list)
        for p in plan.verify:
            for t in p.toys:
                hold_parts[t.toy_id].append(f"{p.part_name} ({p.part_id})")
        rows = self._rows(fid)
        recall = [s.NoticeToy(toy_id=r.toy_id, toy_name=r.toy_name, units_per_year=r.units_per_year, parts_to_check=[])
                  for r in plan.recall]
        hold = [s.NoticeToy(toy_id=r["toy_id"], toy_name=r["toy_name"], units_per_year=r["units_per_year"],
                            parts_to_check=hold_parts[r["toy_id"]]) for r in rows if r["status"] == "POSSIBLE"]
        flags = [s.NoticeFlag(supplier_name=self.cat.suppliers[sid].name, status=f.status, since=f.flagged_at)
                 for sid, f in sorted(self.state.flags.items())]
        return s.RetailerNotice(finisher_id=fid, finisher_name=name, orders_blocked=plan.orders_blocked, flags=flags,
                                recall=recall, hold=hold, unaffected_toys=plan.unaffected.toys, toy_count=plan.toy_count,
                                text=_notice_text(name, flags, recall, hold, plan.unaffected.toys, plan.toy_count))

    # ---- writes --------------------------------------------------------------
    def _open_flag(self, sid: str) -> FlagRec:
        flag = self.flags.open_flag(sid)
        if flag is None:
            raise ApiError(409, "SUPPLIER_NOT_FLAGGED", f"Supplier {sid} has no open flag")
        return flag

    def _transition(self, flag: FlagRec, expect: dict, values: dict) -> FlagRec:
        """Apply a review step only if the flag is still as we read it (the repository makes this atomic)."""
        try:
            row = self.flags.transition(flag.id, expect, values)
        except FlagChanged:
            raise ApiError(409, "FLAG_CHANGED", "The flag was changed by someone else. Reload and try again.") from None
        self._state = None
        return row

    def flag(self, sid: str, body: s.FlagCreate) -> s.FlagResult:
        self.supplier(sid)
        self.finisher(body.flagged_by_finisher_id)
        targets = [sid, *self._check_related(sid, body.also_flag)]
        already = [t for t in targets if t in self.state.flags]
        if already:
            raise ApiError(409, "SUPPLIER_ALREADY_FLAGGED", f"Already flagged: {', '.join(already)}")
        new = [NewFlag(supplier_id=t, reason=body.reason, flagged_by_finisher_id=body.flagged_by_finisher_id,
                       related_to_supplier_id=None if t == sid else sid,
                       factory_ids=tuple(self.cat.factories_of(t)))  # captured now; they stay flagged if they move
               for t in targets]
        try:
            rows = self.flags.create(new)
        except OpenFlagExists as e:  # a concurrent request flagged one of them first
            raise ApiError(409, "SUPPLIER_ALREADY_FLAGGED", f"Already flagged: {', '.join(e.supplier_ids)}") from None
        self._state = None
        return s.FlagResult(flags=[self.flag_out(r) for r in rows])

    def verify(self, sid: str, body: s.FlagVerify) -> s.FlagOut:
        self.supplier(sid)
        self.finisher(body.finisher_id)
        flag = self._open_flag(sid)
        if flag.status == "verified":
            raise ApiError(409, "FLAG_ALREADY_VERIFIED", f"The flag on {sid} is already verified")
        if flag.flagged_by_finisher_id == body.finisher_id:
            raise ApiError(403, "SECOND_FINISHER_REQUIRED", "A report must be verified by a finisher other than the one that reported it")
        row = self._transition(flag, {"status": "reported"}, {
            "status": "verified", "verified_by_finisher_id": body.finisher_id,
            "verified_at": datetime.now(UTC), "verification_note": body.note,
        })
        return self.flag_out(row)

    def clear(self, sid: str, body: s.FlagClear) -> s.FlagOut:
        """Unverified: only the reporter can retract. Otherwise two finishers: one requests, a different one confirms."""
        self.supplier(sid)
        self.finisher(body.finisher_id)
        flag = self._open_flag(sid)
        now = datetime.now(UTC)
        cleared = {"status": "cleared", "cleared_by_finisher_id": body.finisher_id, "cleared_at": now, "clear_note": body.clear_note}
        if flag.status == "reported" and flag.flagged_by_finisher_id == body.finisher_id:
            return self.flag_out(self._transition(flag, {"status": "reported"}, cleared))  # retraction
        if flag.status == "reported" and flag.flagged_by_finisher_id is not None:
            raise ApiError(403, "CLEAR_NOT_ALLOWED",
                           f"Only {flag.flagged_by_finisher_id}, who reported it, can retract an unverified report. Verify it first, or ask them.")
        if flag.clear_requested_by_finisher_id is None:
            return self.flag_out(self._transition(flag, {"status": flag.status, "clear_requested_by_finisher_id": None}, {
                "clear_requested_by_finisher_id": body.finisher_id, "clear_requested_at": now, "clear_request_note": body.clear_note,
            }))
        if flag.clear_requested_by_finisher_id == body.finisher_id:
            raise ApiError(409, "CLEAR_ALREADY_REQUESTED", "You already requested clearance; a different finisher must confirm it")
        return self.flag_out(self._transition(
            flag, {"status": flag.status, "clear_requested_by_finisher_id": flag.clear_requested_by_finisher_id}, cleared))


def _notice_text(name: str, flags: list[s.NoticeFlag], recall: list[s.NoticeToy], hold: list[s.NoticeToy],
                 unaffected: int, total: int) -> str:
    def lines(toys: list[s.NoticeToy], with_parts: bool = False) -> str:
        return "\n".join(f"  - {t.toy_name} ({t.toy_id})" + (f": checking {', '.join(t.parts_to_check)}" if with_parts and t.parts_to_check else "")
                         for t in toys)

    who = "; ".join(f"{f.supplier_name} ({'verified' if f.status == 'verified' else 'reported, under verification'}, since {f.since:%d %b %Y})"
                    for f in flags)
    out = [f"Subject: {name}: child-labour supplier flag and recall", "",
           f"{'A supplier' if len(flags) == 1 else 'Suppliers'} used in our toys {'has' if len(flags) == 1 else 'have'} been flagged "
           f"for child labour on FairToy: {who}.", ""]
    if recall:
        share = " This is most of our catalogue." if len(recall) * 2 > total else ""
        out += [f"Recall ({len(recall)} of {total} toys). These contain a part that only comes from a flagged supplier. "
                f"Please stop selling them and return stock.{share}", lines(recall), ""]
    if hold:
        out += [f"On hold pending verification ({len(hold)} {'toy' if len(hold) == 1 else 'toys'}). One of their parts is made by a flagged supplier and by "
                f"another supplier. We are checking purchase records and will confirm recall or release.", lines(hold, True), ""]
    out += [f"Unaffected: {unaffected} of {total} toys can be sold as normal once you lift the hold on our orders.", "",
            "We will send an update when verification is complete or the flag is cleared."]
    return "\n".join(out)
