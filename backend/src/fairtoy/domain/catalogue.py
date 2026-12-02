"""The static catalogue (finishers, suppliers, factories, parts, toys, BOMs) and the supply graph built from it."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from .exposure import Graph, Offering, OfferingKey, Source
from .records import FactoryRec, FinisherRec, SupplierRec


def group_key(supplier_name: str) -> str | None:
    """'Keyuan Fabrication' -> 'Keyuan'; 'Bao Sheng Plastics' -> 'Bao Sheng'.

    shortcut: a heuristic. The data has no ownership field, but 14 groups of suppliers share a name apart from the
    last word (the brief's own examples, Keyuan and Aequs, are among them), and they are treated as probable sister
    companies. Real ownership data would replace this function and nothing else.
    """
    words = supplier_name.split()
    return " ".join(words[:-1]) if len(words) > 1 else None


@dataclass(frozen=True)
class Catalogue:
    version: str | None
    graph: Graph
    finishers: dict[str, FinisherRec]
    suppliers: dict[str, SupplierRec]
    factories: dict[str, FactoryRec]
    part_names: dict[str, str]
    toy_names: dict[str, str]
    unit_cost: dict[tuple[str, str], int]  # (part_id, factory_id) -> cents
    finishers_by_design: dict[str, list[str]]
    designs_by_supplier: dict[str, set[str]]  # designs whose BOM uses any part the supplier makes
    groups: dict[str, tuple[str, ...]]  # group key -> member supplier ids (groups of 2+ only)

    def related(self, sid: str) -> tuple[str, ...]:
        key = group_key(self.suppliers[sid].name)
        return tuple(x for x in self.groups.get(key, ()) if x != sid) if key else ()

    def factories_of(self, sid: str) -> list[str]:
        return sorted(f.factory_id for f in self.factories.values() if f.supplier_id == sid)


def build_catalogue(
    version: str | None,
    finishers: Iterable[FinisherRec],
    suppliers: Iterable[SupplierRec],
    factories: Iterable[FactoryRec],
    part_names: dict[str, str],
    toy_names: dict[str, str],
    part_sources: Iterable[tuple[str, str, int]],  # (part_id, factory_id, unit_cost_cents), ordered
    bom_lines: Iterable[tuple[str, str, int]],  # (toy_id, part_id, quantity), ordered
    offerings: Iterable[tuple[str, str, int, int]],  # (finisher_id, toy_id, retail_price_cents, units_per_year)
) -> Catalogue:
    fins = {f.finisher_id: f for f in finishers}
    sups = {x.supplier_id: x for x in suppliers}
    facs = {f.factory_id: f for f in factories}
    sources: dict[str, list[Source]] = defaultdict(list)
    unit_cost = {}
    for part_id, factory_id, cost in part_sources:
        sources[part_id].append(Source(part_id, facs[factory_id].supplier_id, factory_id))
        unit_cost[(part_id, factory_id)] = cost
    bom: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for toy_id, part_id, qty in bom_lines:
        bom[toy_id].append((part_id, qty))
    offers: dict[OfferingKey, Offering] = {}
    finishers_by_design: dict[str, list[str]] = defaultdict(list)
    for fid, toy_id, price, units in offerings:
        offers[(fid, toy_id)] = Offering(fid, toy_id, price, units)
        finishers_by_design[toy_id].append(fid)
    designs_by_supplier: dict[str, set[str]] = defaultdict(set)
    for toy_id, lines in bom.items():
        for part_id, _ in lines:
            for src in sources[part_id]:
                designs_by_supplier[src.supplier_id].add(toy_id)
    members: dict[str, list[str]] = defaultdict(list)
    for sid, sup in sorted(sups.items()):
        if key := group_key(sup.name):
            members[key].append(sid)
    graph = Graph(offers, {k: tuple(v) for k, v in bom.items()}, {k: tuple(v) for k, v in sources.items()})
    return Catalogue(version, graph, fins, sups, facs, part_names, toy_names, unit_cost, dict(finishers_by_design),
                     dict(designs_by_supplier), {k: tuple(v) for k, v in members.items() if len(v) > 1})
