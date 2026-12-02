# FairToy — shared context for all specs

## Assignment (TRACT Fullstack take-home, 1–3 hours of build time)
FairToy is a SaaS platform for **Finishers** (toy brands). A Finisher inputs suppliers, parts and toys.
When a Finisher identifies a supplier using child labour, they **flag** it; the platform computes all
affected toys and shows them, traceable toy → part → supplier (→ factory).

Minimum:
1. See their toys and the relation between toys, parts and suppliers.
2. Flag a supplier as using child labour.
3. See which toys are affected, traceable from toy back through parts to the triggering supplier.

Optional extras are welcome. Out of scope (not assessed): auth/accounts/multi-tenancy, deployment,
realtime, alerting/notifications. Tech: **Python API**, **React frontend**, everything else free choice.
Graders value deliberate modelling of a messy domain, what is built and what is left out, and
choices the author can defend. Keep the build realistic for ~3 hours: specs should mark
MUST / SHOULD / COULD (stretch) explicitly.

Business rule: retailers halt all orders from a finisher whose toys contain child-labour parts until
recalled. So exposure is measured per toy, and impact (units/year, revenue) matters to the finisher.

## Raw data (copied to `data/raw/`)
| file | rows | columns |
|---|---|---|
| finishers.csv | 8 | finisher_id, finisher_name, hq_country |
| suppliers.csv | 50 | supplier_id, supplier_name, hq_country |
| factories.csv | 232 | factory_id, supplier_id, factory_name, address_line, city, country |
| parts.csv | 422 | part_id, part_name, supplier_id, factory_id, unit_cost_usd |
| toys.csv | 305 | toy_id, toy_name, finisher_id, retail_price_usd, units_per_year |
| bill_of_materials.csv | 10,463 | toy_id, part_id, quantity (~34 parts per toy) |

## Profiled facts (verified by script)
- **parts.csv: part_id is NOT unique.** 400 distinct part_ids over 422 rows; 22 part_ids appear with
  2 different (supplier, factory, unit_cost) rows, e.g. PRT-0028 (SUP-011/FAC-0051 $6.10 and
  SUP-040/FAC-0185 $7.41). Read as: a part spec that is **dual-sourced**. The BOM references only
  part_id, so for a dual-sourced part we cannot know which source went into a given toy.
- **toys.csv: toy_id is NOT unique.** TOY-0028, TOY-0036, TOY-0092, TOY-0108, TOY-0270 each appear
  twice with the same name but different finisher_id, price and volume (e.g. TOY-0036 Harvest
  Cottage for FIN-008 and FIN-004). The BOM keys on toy_id only, so both rows share one BOM.
- parts.supplier_id always matches factories.supplier_id for the referenced factory (redundant column).
- BOM: no duplicate rows, no duplicate (toy, part) pairs, no orphan ids, all quantities positive ints.
  Every toy has a BOM, every part is used.
- SUP-038 Sunrise Group has no factories and no parts.
- 6 factories have blank address_line and city (country only). Factory names repeat within a
  supplier (e.g. two "Everstar Group — Penang Plant" with different addresses).
- Supplier hq_country is often unrelated to the countries of its factories.
- No retailer or basic-materials data is provided.

## Deliverables layout
- `specs/01-data.md` — data model, ingestion/normalisation, exposure algorithm
- `specs/02-backend.md` — Python API
- `specs/03-frontend.md` — React app
- `specs/04-reconciled.md` — reconciler's final unified spec + decision log
Repo root: `/Users/argishti/Desktop/Tract/fairtoy` (empty apart from `data/raw` and `specs`).
