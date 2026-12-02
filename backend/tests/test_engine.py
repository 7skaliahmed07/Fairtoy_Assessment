"""Engine cases from 02 §7.2 on a hand-built mini-graph (04 §5.3)."""

from fairtoy.domain.exposure import Graph, Offering, Source, compute_exposure

A1 = Source("A", "S1", "FA")
B1, B2 = Source("B", "S1", "FB1"), Source("B", "S2", "FB2")
C3 = Source("C", "S3", "FC")
D1a, D1b = Source("D", "S1", "FD1"), Source("D", "S1", "FD2")  # two factories, same supplier


def graph() -> Graph:
    bom = {"T1": (("A", 1),), "T2": (("B", 2),), "T3": (("C", 1),), "T4": (("A", 1), ("B", 3)), "T5": (("B", 1),), "T7": (("D", 1),)}
    offerings = {("F1", t): Offering("F1", t, 100, 10) for t in bom}
    offerings[("F2", "T5")] = Offering("F2", "T5", 200, 5)
    sources = {"A": (A1,), "B": (B1, B2), "C": (C3,), "D": (D1a, D1b)}
    return Graph(offerings, bom, sources)


def statuses(flagged):
    return {k: v.status for k, v in compute_exposure(graph(), frozenset(flagged)).items()}


def test_1_no_flags_all_clear():
    res = compute_exposure(graph(), frozenset())
    assert all(v.status == "CLEAR" and v.hits == () for v in res.values())


def test_2_sole_source_confirmed_dual_source_possible():
    res = compute_exposure(graph(), frozenset({"S1"}))
    assert res[("F1", "T1")].status == "CONFIRMED"
    assert res[("F1", "T2")].status == "POSSIBLE"
    assert res[("F1", "T2")].hits[0].flagged_sources == (B1,)
    assert res[("F1", "T3")].status == "CLEAR"
    t4 = res[("F1", "T4")]
    assert t4.status == "CONFIRMED"
    assert [(h.part_id, h.quantity, h.status) for h in t4.hits] == [("A", 1, "CONFIRMED"), ("B", 3, "POSSIBLE")]


def test_3_other_source_of_dual_part():
    s = statuses({"S2"})
    assert s[("F1", "T2")] == "POSSIBLE" and s[("F1", "T1")] == "CLEAR"


def test_4_both_sources_flagged_confirmed():
    assert statuses({"S1", "S2"})[("F1", "T2")] == "CONFIRMED"


def test_5_offerings_sharing_a_design_share_the_result():
    res = compute_exposure(graph(), frozenset({"S1"}))
    assert res[("F1", "T5")] == res[("F2", "T5")]
    assert res[("F1", "T5")].status == "POSSIBLE" and len(res[("F1", "T5")].hits) == 1


def test_6_unknown_supplier_is_harmless():
    assert set(statuses({"S9"}).values()) == {"CLEAR"}


def test_7_two_sources_same_supplier_confirmed():
    assert statuses({"S1"})[("F1", "T7")] == "CONFIRMED"


def test_8_deterministic():
    f = frozenset({"S1", "S3"})
    assert compute_exposure(graph(), f) == compute_exposure(graph(), f)


def test_9_captured_factory_stays_flagged_after_changing_supplier():
    from fairtoy.domain.exposure import Flagged

    g = graph()
    moved = Source("A", "S7", "FA")  # FA used to belong to S1; the catalogue now says S7
    g = Graph(g.offerings, g.bom, {**g.sources, "A": (moved,)})
    assert compute_exposure(g, frozenset({"S1"}))[("F1", "T1")].status == "CLEAR"  # supplier-only flag: silently clear
    res = compute_exposure(g, Flagged(suppliers=frozenset({"S1"}), factories=frozenset({"FA"})))
    assert res[("F1", "T1")].status == "CONFIRMED"
    assert res[("F1", "T1")].hits[0].flagged_sources == (moved,)
