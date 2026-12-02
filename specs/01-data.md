# 01 — Data spec: model, ingestion, exposure

Scope: everything below the API layer. `02-backend.md` owns routes and payload names; this file owns
tables, the seed pipeline, the exposure algorithm and the data-level test fixtures. Every number in
this file was recomputed from `data/raw/*.csv` with a throwaway script (not committed).

Stack baseline is kept: Python 3.12, SQLAlchemy 2.0, SQLite, one idempotent seed script. Two
deliberate additions: money as **integer cents** (SQLite has no decimal type, and SQLAlchemy's
`Numeric` on SQLite rounds through float) and **partial/expression indexes** (SQLite supports both)
to enforce "one active flag per target".

Priority tags: **[MUST]** = needed for the three minimum requirements, **[SHOULD]** = cheap and
improves the defence, **[COULD]** = stretch.

---

## 0. Profile corrections and additions

The shared profile in `00-context.md` is mostly right. Corrections and new facts:

| # | Finding | Evidence | Consequence |
|---|---|---|---|
| C1 | **factories.csv has 232 data rows, not 231.** The last line has no trailing newline, so `wc -l` undercounts. IDs run FAC-0001..FAC-0232 with no gaps. | csv parse = 232 rows | Seed expects 232. |
| C2 | **All files use CRLF line endings and UTF-8** (factory names contain an em dash `—`). | `od -c` shows `\r\n` | Open with `encoding="utf-8-sig", newline=""`. |
| C3 | ID formats are clean: `FIN-\d{3}`, `SUP-\d{3}`, `FAC-\d{4}`, `PRT-\d{4}` (PRT-0001..0400), `TOY-\d{4}` (TOY-0001..0300, 300 distinct across 305 rows). | regex check | Validate the format at ingest. |
| C4 | **Unit costs are not coherent with retail prices.** For every one of the 305 toys, Σ(qty × cheapest source cost) is greater than the retail price: 3.9× to 155×, median 16.6×. Example: TOY-0051 (FIN-005) retails at $6.66, but its BOM costs $1,033.54. | computed | Do **not** compute margin or profit. Show part costs as raw facts and label the cost metric "flagged part cost per unit (as supplied)". Emit one `BOM_COST_EXCEEDS_PRICE` warning. |
| C5 | Ranges: price $5.32–$89.48; units/yr 25,195–3,998,685; unit cost $0.07–$7.42; qty 1–12; BOM lines per toy 18–50. Prices and costs have 1 or 2 decimals. | | Cents fit easily in an int. Largest revenue for one row ≈ 8,948¢ × 4.0M ≈ 3.6e10, which fits in int64. |
| C6 | **Fan-out is extreme.** Every supplier that has parts touches toys of **all 8 finishers**. Flagging one supplier CONFIRMS between 51 and 213 of the 300 toy designs (SUP-046 lowest, SUP-008 highest). | §4.6 | Exposure lists need sort, filter and pagination (see `03-frontend.md`). Expect "1 flag ⇒ about 1/3 of the portfolio" in the demo. |
| C7 | Each toy design uses 15–37 distinct suppliers, 16–53 factories and up to 12 countries. 269 of 300 designs contain at least one dual-sourced part (max 6 per toy). | | Traces are wide, not deep. The UI should group trace lines by part. |
| C8 | Dual-sourced parts: always exactly 2 sources, same `part_name`, **different suppliers** and different factories, no exact duplicate rows. Each one is used in 19–35 BOMs. | | Confirms the "one spec, two sources" reading. |
| C9 | 46 of 232 factories are referenced by no part (186 are used). FAC-0131 is both blank-address and unused. | | Info-level issue. Still loaded, because flags and traces can show them. |
| C10 | Blank-address factories (country only): FAC-0032, FAC-0035 (SUP-007), FAC-0037 (SUP-008), FAC-0131, FAC-0135 (SUP-028), FAC-0197 (SUP-042). Five of them supply parts. | | Store as NULL and show "address unknown". |
| C11 | 26 (supplier, factory_name) pairs repeat with different addresses, e.g. FAC-0012 and FAC-0014, both "Everstar Group — Penang Plant". | | `factory_name` is not unique. The UI must show the id and city next to the name. |
| C12 | 38 of 49 suppliers that have factories have none in their HQ country. | | Expected for trading groups. Not an issue, no warning. |
| C13 | Duplicated toy_ids share one BOM (the BOM keys on toy_id only), so both finishers' rows always get the same exposure status. Prices differ by at most about 3%; volumes differ a lot. | §4.6 T8 | Supports the shared-design model in §1(b). |

---

## 1. Domain interpretation and quirk decisions

| Entity | What it really is |
|---|---|
| Finisher | A toy brand. It is the platform's user and owns a portfolio of toys. |
| Supplier | A legal or commercial entity that supplies parts and operates 0..n factories. Flags target suppliers. |
| Factory | A physical production site that belongs to exactly one supplier. It is the most concrete point of origin. |
| Part | A **part specification** (part_id + name), e.g. "PRT-0212 hair fibre". |
| PartSource | One approved way to obtain a part: a specific factory (and therefore supplier) at a unit cost. A part has 1..2 sources. |
| Toy (design) | A toy design (toy_id + name) and its **bill of materials**. |
| FinisherToy (offering) | A finisher selling a toy design at a price and annual volume. This is the unit retailers halt and the unit we report exposure on. |
| BomLine | A design contains a part in a given quantity. |

### (a) Non-unique part_id → `part` + `part_source` [MUST]
- **Decision:** `part(part_id PK, part_name)` plus `part_source(id, part_id, factory_id, unit_cost_cents)` with `UNIQUE(part_id, factory_id)`. The BOM references `part.part_id`. Because the BOM cannot say which source went into a toy, every source of a part is a *candidate* origin for that toy (see the exposure statuses in §4).
- **Rejected alternatives:**
  - Keep the first row per part_id. This silently drops 22 sources, so a flagged alternative supplier would be invisible. That is a false negative, the worst failure for this product.
  - Surrogate per row with the BOM re-pointed to one of them. The BOM gives no basis for picking one.
  - Treat the two rows as distinct parts (`PRT-0028-a`, `-b`). Same problem, and it invents ids the finisher never used.

### (b) Non-unique toy_id → `toy` (design) + `finisher_toy` (offering) [MUST]
- **Decision:** `toy(toy_id PK, toy_name)` holds the design. The BOM attaches to it once via `bom_line(toy_id, part_id)`. `finisher_toy` has the **composite PK `(finisher_id, toy_id)`** and holds price and volume. Of the 300 designs, 295 have one offering and 5 have two (TOY-0028, -0036, -0092, -0108, -0270).
- The data supports this reading: the name is identical, the BOM is necessarily shared, and price and volume vary like a per-brand listing. It is the same shape as Part / PartSource, which keeps the model consistent.
- No surrogate key: the natural composite key is stable across re-seeds, so flags, URLs and tests can reference it. In the API an offering is addressed as `(finisher_id, toy_id)`, e.g. `/finishers/FIN-004/toys/TOY-0036`.
- **Rejected alternatives:**
  - A surrogate `toy.id` with the BOM duplicated per row. That duplicates 5 BOMs (about 180 rows), and they could drift apart later.
  - Treating them as distinct toys with a renamed id. Same objection as in (a).
  - Keeping only one row. That drops a finisher's revenue from impact metrics.
- **Reporting rule:** exposure is reported per **offering** (305 rows) because retailers halt orders per finisher. "Distinct designs" (300) appears only as a secondary count.

### (c) SUP-038 Sunrise Group (no factories, no parts) [MUST]
- **Decision:** load it. It is listed and flaggable. Flagging it yields 0 affected toys, and the UI says "no parts on record" rather than hiding the supplier. Ingest emits `SUPPLIER_WITHOUT_FACTORIES` (warning).
- **Rejected:** dropping it. A finisher may receive an allegation about a supplier before its parts are catalogued, and the flag record has value on its own (it is an audit fact).

### (d) Blank factory addresses [MUST]
- **Decision:** `address_line` and `city` are nullable, and empty strings become NULL. `country` is NOT NULL. Emit one `FACTORY_ADDRESS_MISSING` warning per factory (6 in total).
- **Rejected:** rejecting the row, which would orphan 13 part sources across 5 factories and hide real exposure. Also rejected: placeholder text such as "Unknown", which pollutes the data with fake values.

### (e) Redundant `parts.supplier_id` [MUST]
- **Decision:** validate it, then drop it. The supplier is derived as `part_source → factory.supplier_id`. If a row's supplier_id does not equal its factory's supplier, the row is **rejected** with `PART_SUPPLIER_FACTORY_MISMATCH` (0 occurrences today).
- **Rejected:** storing it as well. Two sources of truth that can disagree, with no benefit at this size (one extra join).

### (f) Retailers and basic materials are absent [MUST: not modelled]
- **Decision:** no tables. The retailer business rule appears only as *framing* of the impact metrics ("revenue at risk of an order halt"). Tier-2 materials are out of scope (see §7).
- **Rejected:** placeholder tables with no data. They add speculative schema the grader would rightly question.

### (g) Flags are global and supplier-scoped [MUST]; factory-scoped [COULD]
- A child-labour finding is a fact about a supplier (or a site), not about a finisher. With no multi-tenancy, a flag is **global**: it affects every finisher using that supplier. The optional `raised_by_finisher_id` [SHOULD] records attribution.
- The schema allows `factory_id` on a flag now (nullable, cheap). MUST builds and tests supplier-scope only. Factory-scope is COULD, and the algorithm in §4 already handles it.
- **Rejected:** per-finisher flags. That is multi-tenancy, which is out of scope.

---

## 2. Normalised schema (SQLite, SQLAlchemy 2.0)

Conventions: catalogue PKs are the **natural string ids from the CSVs**, so flags survive a re-seed and tests can use real ids. Money is integer cents (`*_cents`). Timestamps are ISO-8601 UTC TEXT (SQLAlchemy `DateTime(timezone=True)`). Run `PRAGMA foreign_keys=ON` on every connection (SQLAlchemy `connect` event).

### 2.1 Catalogue [MUST]

| Table | Column | Type | Constraints |
|---|---|---|---|
| **finisher** | finisher_id | TEXT | PK, CHECK GLOB 'FIN-[0-9][0-9][0-9]' |
| | name | TEXT | NOT NULL |
| | hq_country | TEXT | NOT NULL |
| **supplier** | supplier_id | TEXT | PK |
| | name | TEXT | NOT NULL |
| | hq_country | TEXT | NOT NULL |
| **factory** | factory_id | TEXT | PK |
| | supplier_id | TEXT | NOT NULL FK→supplier, INDEX |
| | name | TEXT | NOT NULL (not unique, C11) |
| | address_line | TEXT | NULL |
| | city | TEXT | NULL |
| | country | TEXT | NOT NULL, INDEX |
| **part** | part_id | TEXT | PK |
| | part_name | TEXT | NOT NULL, INDEX |
| **part_source** | id | INTEGER | PK autoincrement |
| | part_id | TEXT | NOT NULL FK→part |
| | factory_id | TEXT | NOT NULL FK→factory, INDEX |
| | unit_cost_cents | INTEGER | NOT NULL CHECK ≥ 0 |
| | | | UNIQUE(part_id, factory_id) |
| **toy** | toy_id | TEXT | PK |
| | name | TEXT | NOT NULL |
| **finisher_toy** | finisher_id | TEXT | FK→finisher |
| | toy_id | TEXT | FK→toy, INDEX |
| | retail_price_cents | INTEGER | NOT NULL CHECK > 0 |
| | units_per_year | INTEGER | NOT NULL CHECK ≥ 0 |
| | | | PK(finisher_id, toy_id) |
| **bom_line** | toy_id | TEXT | FK→toy |
| | part_id | TEXT | FK→part, INDEX |
| | quantity | INTEGER | NOT NULL CHECK > 0 |
| | | | PK(toy_id, part_id) |

Supplier per part source is always `factory.supplier_id`; there is no `supplier_id` column on part_source (§1e). A view `v_part_source` (part_source ⋈ factory ⋈ supplier) [SHOULD] gives the API flat source rows.

Expected row counts after seeding: finisher 8, supplier 50, factory 232, part 400, part_source 422, toy 300, finisher_toy 305, bom_line 10,463.

### 2.2 Flags with history [MUST, factory scope COULD]

**supplier_flag**: one row per flag episode. A row is never deleted. Clearing a flag sets `status='cleared'`. Re-flagging after a clear inserts a new row, so the table itself is the audit history.

| Column | Type | Constraints / meaning |
|---|---|---|
| id | INTEGER | PK |
| supplier_id | TEXT | NOT NULL FK→supplier, INDEX |
| factory_id | TEXT | NULL FK→factory. NULL = the whole supplier [MUST]. Set = that site only [COULD]. App-level check: the factory must belong to `supplier_id`. |
| status | TEXT | NOT NULL CHECK IN ('active','cleared') |
| reason | TEXT | NOT NULL, 3–500 chars (e.g. "Audit report: under-16 workers on line 3") |
| note | TEXT | NULL. Free text or evidence link. |
| raised_by_finisher_id | TEXT | NULL FK→finisher [SHOULD]. Attribution only; does not scope the flag. |
| created_at | TEXT | NOT NULL, UTC |
| cleared_at | TEXT | NULL |
| clear_note | TEXT | NULL. Why it was cleared (e.g. "Remediation verified"). |
| | | CHECK ((status='active') = (cleared_at IS NULL)) |
| | | **UNIQUE INDEX ux_flag_active ON supplier_flag(supplier_id, COALESCE(factory_id,'')) WHERE status='active'**, i.e. at most one active flag per target. |

- Flag → 409 if an active flag already exists for that target (enforced by the index; the API maps IntegrityError to 409).
- Clear → only `active` rows can be cleared; clearing a cleared flag returns 409.
- History = `SELECT * FROM supplier_flag WHERE supplier_id=? ORDER BY created_at DESC`.
- Rejected: a separate `flag_event` log table. Immutable rows plus a single state transition are enough to audit a two-state lifecycle. Revisit if flags gain more states (e.g. `under_review`).

### 2.3 Ingestion bookkeeping [SHOULD]

| Table | Columns |
|---|---|
| **ingestion_run** | id INTEGER PK, started_at, finished_at, status TEXT CHECK IN ('succeeded','succeeded_with_issues','failed','skipped_unchanged'), source_hashes TEXT (JSON {file: sha256}), counts TEXT (JSON {table: {read, loaded, rejected}}) |
| **data_issue** | id INTEGER PK, run_id FK→ingestion_run INDEX, severity TEXT CHECK IN ('error','warning','info'), code TEXT INDEX, entity TEXT (table name), entity_id TEXT NULL, source_file TEXT, source_line INTEGER NULL, message TEXT, details TEXT (JSON) |

The UI's data-quality panel reads the issues of the latest non-skipped run.

---

## 3. Ingestion pipeline

Entry point: `python -m app.seed [--data data/raw] [--db fairtoy.db] [--force]`. The app also calls it on startup if the catalogue is empty [SHOULD], so `docker compose up` or `uvicorn` gives a working demo.

### 3.1 Steps
1. **Hash** each of the 6 files (sha256). If the hashes equal the latest `succeeded*` run and `--force` is not set, record `skipped_unchanged` and exit 0.
2. **Read** each file with `csv.DictReader(open(p, encoding="utf-8-sig", newline=""))`. Missing file or header mismatch → run `failed`, nothing written (fail fast, structural).
3. **Normalise** each cell: strip whitespace; empty string → None; parse money as `Decimal(s)` → `int((d*100).to_integral_value(ROUND_HALF_UP))`; parse ints with `int(s)`.
4. **Validate rows** in dependency order (finisher, supplier, factory, parts, toys, BOM) against in-memory key sets. Rejected rows are excluded and logged as `error` issues; other rows proceed.
5. **Split** the quirks:
   - parts.csv → `part` (dedupe by part_id; the names must agree) and `part_source` (one per row).
   - toys.csv → `toy` (dedupe by toy_id; the names must agree) and `finisher_toy` (one per row).
6. **Cross-entity checks** (warnings/info, §3.3).
7. **Write** in **one transaction**: `PRAGMA defer_foreign_keys=ON`; `DELETE` from bom_line, finisher_toy, part_source, toy, part, factory, supplier, finisher; bulk insert all; commit. `supplier_flag` is **not touched**.
8. **Orphan-flag check (before commit):** if any `supplier_flag` row (active or cleared) references a supplier or factory missing from the new data, the transaction is rolled back and the run is `failed` with `FLAG_TARGET_MISSING`. Flags are audit records, so their targets are never silently deleted; the operator must fix the CSV. This never fires on today's data.
9. **Persist** `ingestion_run` and `data_issue`, then print a summary table to stdout.

**Idempotency:** reruns with unchanged files are skipped by hash. A forced or changed rerun replaces the catalogue wholesale and keeps flags, because they reference stable natural keys. Two consecutive `--force` runs produce identical catalogue tables (test T16).

### 3.2 Reject rules (severity `error`; the row is dropped)

| Code | Rule |
|---|---|
| MISSING_REQUIRED | Any required field empty. Required means every column except factory.address_line and factory.city. |
| BAD_ID_FORMAT | id does not match the pattern in C3 |
| BAD_NUMBER | price, cost or qty not parseable; price ≤ 0; cost < 0; qty ≤ 0; units < 0 |
| DUPLICATE_KEY | Repeated PK in finishers, suppliers or factories; repeated (part_id, factory_id); repeated (finisher_id, toy_id); repeated (toy_id, part_id) in the BOM |
| UNKNOWN_REFERENCE | Any FK not in its parent set (including a reference to a row rejected earlier) |
| PART_SUPPLIER_FACTORY_MISMATCH | parts.supplier_id ≠ factory.supplier_id |
| CONFLICTING_NAME | The same part_id or toy_id with different names. Reject the later rows; the first row wins. |

Expected on today's data: **0 rejects**.

### 3.3 Warnings and info (the row is loaded)

| Code | Severity | Expected count today |
|---|---|---|
| SUPPLIER_WITHOUT_FACTORIES | warning | 1 (SUP-038) |
| FACTORY_ADDRESS_MISSING | warning | 6 |
| BOM_COST_EXCEEDS_PRICE | warning | 1 aggregate issue, details {toys: 305, min_ratio: 3.9, median: 16.6, max: 155.2} |
| DUAL_SOURCED_PART | info | 22 |
| SHARED_TOY_DESIGN | info | 5 |
| FACTORY_WITHOUT_PARTS | info | 46 |
| DUPLICATE_FACTORY_NAME | info | 26 (one per repeated supplier+name pair) |
| SUPPLIER_WITHOUT_PARTS | info | 1 (SUP-038; covered by the warning above, emitted once) |

The run status is `succeeded_with_issues` if there are any warnings or errors. The counts JSON holds read, loaded and rejected per table.

---

## 4. Exposure algorithm

### 4.1 Definitions

Let **F** be the set of active flags. A part source `s` (part p, factory fa, supplier su) is **flagged** if some f ∈ F has `f.supplier_id = su` and (`f.factory_id IS NULL` or `f.factory_id = fa`).

For each BOM line (toy t, part p, qty q), let `n = |sources(p)|` and `k = |flagged sources(p)|`:

| Line status | Condition | Meaning |
|---|---|---|
| CONFIRMED | k ≥ 1 and k = n | Every possible origin is flagged. This includes a single-sourced part from a flagged supplier, and a dual-sourced part with both suppliers flagged. |
| POSSIBLE | 1 ≤ k < n | The part may have come from a flagged source. An unflagged alternative exists, and the data cannot tell which source was used. |
| (unaffected) | k = 0 | Not part of the trace. |

**Toy status** (per design, so it is identical for all its offerings) = the worst of its line statuses: `CONFIRMED > POSSIBLE > CLEAR`. Enum values are exactly `CONFIRMED`, `POSSIBLE`, `CLEAR`. Suggested UI labels: "Confirmed", "Possibly affected", "Clear". `EXPOSED = CONFIRMED ∪ POSSIBLE` is used in headline totals.

Rejected alternative: treating any flagged source as CONFIRMED (worst case). It is simpler but overstates exposure by 52 designs for SUP-032 alone, and it hides the most actionable fact: *switch this part to its other source*. POSSIBLE carries that fact.

### 4.2 Trace (per affected offering)
```
toy (finisher_id, toy_id, name, status)
 └─ bom_line (part_id, part_name, quantity, line_status, n_sources)
     ├─ source (supplier_id, supplier_name, factory_id, factory_name, city?, country, unit_cost_cents, flagged: true)
     │    └─ flag (flag_id, scope: supplier|factory, reason, created_at)   ← one or more
     └─ source (..., flagged: false)   ← the unflagged alternative; only on POSSIBLE lines
```
Every affected line lists **all** of its sources, so the user sees both the culprit and the alternative.

### 4.3 Impact metrics (per offering, plus rollups)

| Metric | Definition | Tag |
|---|---|---|
| units_per_year | `finisher_toy.units_per_year` | MUST |
| annual_revenue_cents | `retail_price_cents × units_per_year` (revenue at retail that a halt endangers) | MUST |
| revenue_share_of_finisher | annual_revenue / Σ annual_revenue over all of that finisher's offerings | SHOULD |
| affected_lines | (# CONFIRMED lines, # POSSIBLE lines) | MUST |
| flagged_part_cost_cents_per_unit | Σ over affected lines of `qty × max(unit_cost of flagged sources of the line)`. This is an upper bound and is raw, see C4. | COULD |
| Rollup per finisher | count of offerings and Σ revenue by status, and % of finisher totals (count and revenue) | SHOULD |
| Rollup per flag / supplier | # offerings and designs CONFIRMED and POSSIBLE that this supplier *alone* would cause | SHOULD (computed by evaluating with F = {f}) |

Use exact integer arithmetic and format at the edge. Shares are floats rounded to 2 dp in the API.

### 4.4 Compute-on-read (decision)
**Compute on every read; nothing is materialised.** The input is 10,463 BOM lines, 422 sources and a handful of flags. One indexed SQL pass plus Python aggregation runs well under 50 ms. Materialising an `exposure` table would need invalidation on every flag create or clear and every re-seed. That is more code and a staleness bug surface for no measurable gain.
Upgrade path [COULD]: memoise the result keyed by `(max(supplier_flag.id), count of active flags, last ingestion_run.id)`.

Recommended implementation: **one SQL query for flagged sources, then all aggregation in Python** (`exposure.py`, a pure function, easy to unit-test):

```sql
-- Q1: flagged sources (small: a few dozen rows)
SELECT ps.id AS source_id, ps.part_id, ps.factory_id, fa.supplier_id, f.id AS flag_id
FROM supplier_flag f
JOIN factory fa      ON fa.supplier_id = f.supplier_id
                    AND (f.factory_id IS NULL OR f.factory_id = fa.factory_id)
JOIN part_source ps  ON ps.factory_id = fa.factory_id
WHERE f.status = 'active';
```
```python
def compute_exposure(session, finisher_id: str | None = None,
                     flag_ids: set[int] | None = None) -> ExposureResult:
    flagged = q1(session, flag_ids)                       # [(source_id, part_id, factory_id, supplier_id, flag_id)]
    flagged_src_by_part = group(flagged, key=part_id)     # part_id -> {source_id: [flag_id...]}
    if not flagged_src_by_part: return all_clear(...)
    n_sources = {p: n for p, n in session.execute(
        "SELECT part_id, COUNT(*) FROM part_source WHERE part_id IN :parts GROUP BY part_id")}
    line_status = {p: ("CONFIRMED" if len(srcs) == n_sources[p] else "POSSIBLE")
                   for p, srcs in flagged_src_by_part.items()}
    lines = session.execute("SELECT toy_id, part_id, quantity FROM bom_line WHERE part_id IN :parts")
    toy_lines = group(lines, key=toy_id)                  # toy_id -> [(part_id, qty, line_status)]
    toy_status = {t: max(statuses, key=SEVERITY) for t, ...}  # absent => CLEAR
    offerings = session.execute("SELECT * FROM finisher_toy" + (" WHERE finisher_id=:f" if finisher_id else ""))
    return [Offering(..., status=toy_status.get(o.toy_id, "CLEAR"),
                     revenue=o.retail_price_cents*o.units_per_year, lines=toy_lines.get(o.toy_id, []))
            for o in offerings] + rollups
```
The trace detail for a single offering then fetches all sources of that toy's affected parts via `v_part_source`.

An equivalent pure-SQL status query (handy for a summary endpoint or for test cross-checks):
```sql
WITH fs AS (/* Q1 */),
pe AS (SELECT ps.part_id, COUNT(DISTINCT ps.id) n, COUNT(DISTINCT fs.source_id) k
       FROM part_source ps LEFT JOIN fs ON fs.source_id = ps.id
       GROUP BY ps.part_id HAVING k > 0),
tl AS (SELECT b.toy_id, MAX(CASE WHEN pe.k = pe.n THEN 2 ELSE 1 END) sev
       FROM bom_line b JOIN pe USING (part_id) GROUP BY b.toy_id)
SELECT o.finisher_id, o.toy_id,
       CASE COALESCE(tl.sev,0) WHEN 2 THEN 'CONFIRMED' WHEN 1 THEN 'POSSIBLE' ELSE 'CLEAR' END AS status,
       o.retail_price_cents * o.units_per_year AS annual_revenue_cents
FROM finisher_toy o LEFT JOIN tl USING (toy_id)
WHERE (:finisher_id IS NULL OR o.finisher_id = :finisher_id);
```
`COUNT(DISTINCT source_id)` makes overlapping flags safe. For example, an active supplier flag plus an active factory flag on the same supplier count each source once. The trace then lists both flags on that source.

**What-if preview [COULD]:** call `compute_exposure(flag_ids=...)` with a hypothetical supplier added. It reuses the same function and gives a "Preview impact" before confirming a flag.

### 4.5 Worked example: flag SUP-032 Fortis Components
SUP-032 has 6 factories and supplies 5 part sources, all from 3 factories:

| Part | Name | Factory (country) | Cost | Sources | Line status |
|---|---|---|---|---|---|
| PRT-0145 | die-cast chassis | FAC-0147 Penang (Malaysia) | $1.92 | 1 | CONFIRMED |
| PRT-0063 | joint hinge | FAC-0151 Noida (India) | $5.63 | 1 | CONFIRMED |
| PRT-0241 | printed decal | FAC-0146 Shenzhen (China) | $4.67 | 1 | CONFIRMED |
| PRT-0212 | hair fibre | FAC-0147 Penang (Malaysia) | $1.52 | 2 (alt: SUP-030 FAC-0142 $1.67) | POSSIBLE |
| PRT-0271 | hair fibre | FAC-0151 Noida (India) | $5.02 | 2 (alt: SUP-012 FAC-0056 $5.44) | POSSIBLE |

Result: **58 CONFIRMED, 53 POSSIBLE, 194 CLEAR offerings** (designs: 58 / 52 / 190). 11 designs have both confirmed and possible lines and count as CONFIRMED. All 8 finishers are hit.
- Revenue: CONFIRMED $6,135,965,550.11; POSSIBLE $3,476,831,526.33; units 123,115,458 / 90,709,735.
- Per finisher (C/P/Clear): FIN-001 11/4/21, FIN-002 6/7/27, FIN-003 9/8/20, FIN-004 9/5/28, FIN-005 4/8/23, FIN-006 4/7/26, FIN-007 11/5/20, FIN-008 4/9/29.
- FIN-001 (Brightwell Toys, 36 offerings, $3,488,275,563.40): CONFIRMED 11 offerings = $1,407,537,252.72 = **40.35 %** of revenue; POSSIBLE 4 = $184,693,811.43 = 5.29 %.
- Trace, CONFIRMED: **FIN-002 / TOY-0294 Bramble Playhouse** ($82.79 × 1,585,003 = $131,222,398.37/yr) → BOM line PRT-0145 die-cast chassis × 3 → only source SUP-032 / FAC-0147 Fortis Components — Penang Plant, Penang, Malaysia, $1.92 → flag. Flagged part cost per unit = 3 × 1.92 = $5.76.
- Trace, POSSIBLE: **FIN-006 / TOY-0001 Meadow Wagon** → PRT-0212 hair fibre × 5 → sources: SUP-032 FAC-0147 $1.52 (**flagged**) and SUP-030 FAC-0142 Primero Plastics — Penang Plant $1.67 (clear alternative).

### 4.6 Fan-out reference (single-supplier flag, offering counts C / P)
Top: SUP-008 218/6, SUP-014 210/13, SUP-030 204/9. Bottom: SUP-046 53/0, SUP-032 58/53, SUP-023 77/0. SUP-038: 0/0. Every supplier with parts hits all 8 finishers with at least one CONFIRMED toy. Flagging all 50 suppliers → 305/305 CONFIRMED.

---

## 5. Finisher scoping [MUST]

- There is no auth. A **finisher selector** in the app header lists the 8 finishers plus "All finishers". The selection lives in the URL (`?finisher=FIN-004`) so views are shareable, and it defaults to "All finishers" on first load.
- Data filtering rules:

| Data | Scoped by finisher? | Rule |
|---|---|---|
| Toys / offerings list, exposure list, rollups | **Yes** | `WHERE finisher_toy.finisher_id = :f`. "All" = no filter, with one row per offering, so shared designs appear twice with their finisher shown. |
| Toy detail / BOM / trace | Yes (addressed by `(finisher_id, toy_id)`) | The BOM is the shared design's BOM. Show "also sold by FIN-xxx" for shared designs [SHOULD]. |
| Suppliers list | Optional | With a finisher selected, show `toys_using` = # of that finisher's offerings whose BOM includes any source of the supplier, and allow sorting by it [SHOULD]. Suppliers with 0 remain visible (SUP-038 must be flaggable). |
| Parts list | Optional | Same idea: `used_in` count within the finisher's toys. |
| Flags | **No (global)** | Any finisher view can raise or clear. `raised_by_finisher_id` = current selection, or NULL for "All" [SHOULD]. |
| Data-quality issues | No | Global. |

- The backend validates `finisher_id`; an unknown id returns 404. All aggregates (shares) use the selected finisher's own totals as the denominator. In "All" mode the denominator is the platform total ($27,748,792,504.75 over 305 offerings).

---

## 6. Data-level test fixtures (pytest, against the real CSVs seeded into a temp SQLite)

| ID | Setup | Expected | Tag |
|---|---|---|---|
| T1 | seed | counts: finisher 8, supplier 50, factory 232, part 400, part_source 422, toy 300, finisher_toy 305, bom_line 10,463; 0 errors | MUST |
| T2 | seed | issues: SUPPLIER_WITHOUT_FACTORIES=1, FACTORY_ADDRESS_MISSING=6, DUAL_SOURCED_PART=22, SHARED_TOY_DESIGN=5, FACTORY_WITHOUT_PARTS=46, DUPLICATE_FACTORY_NAME=26, BOM_COST_EXCEEDS_PRICE=1 | SHOULD |
| T3 | seed | PRT-0028 has 2 sources {SUP-011/FAC-0051 610¢, SUP-040/FAC-0185 741¢}; TOY-0036 has offerings FIN-008 (1194¢, 3,990,473) and FIN-004 (1234¢, 2,371,792), both with a 28-line BOM; FAC-0032 address_line and city are NULL | MUST |
| T4 | no flags | 305 CLEAR | MUST |
| T5 | flag SUP-038 | flag created; 305 CLEAR | MUST |
| T6 | flag SUP-046 | 53 CONFIRMED / 0 POSSIBLE / 252 CLEAR offerings (51 designs); CONFIRMED revenue 465,127,226,592¢; units 97,346,183 | MUST |
| T7 | flag SUP-032 | 58 / 53 / 194 offerings; designs 58 / 52 / 190; revenue C 613,596,555,011¢, P 347,683,152,633¢ | MUST |
| T8 | flag SUP-032 | TOY-0108 Rocket Doll is POSSIBLE for **both** FIN-007 and FIN-006, via PRT-0212 × 7 (shared design) | MUST |
| T9 | flag SUP-032 | FIN-002/TOY-0294 is CONFIRMED; trace = exactly 1 line PRT-0145 × 3 → SUP-032/FAC-0147, Malaysia; flagged part cost 576¢ | MUST |
| T10 | flag SUP-032 | FIN-006/TOY-0001 is POSSIBLE; line PRT-0212 × 5 lists 2 sources, flagged SUP-032/FAC-0147 and unflagged SUP-030/FAC-0142 | MUST |
| T11 | flag SUP-032 | FIN-007/TOY-0062 is CONFIRMED with lines PRT-0063 × 1 (C), PRT-0241 × 3 (C), PRT-0271 × 7 (P) | SHOULD |
| T12 | flag SUP-028 only, then add SUP-012 | SUP-028 alone: 121 / 42 / 142 and TOY-0001 is POSSIBLE. With SUP-012 added: 231 / 17 / 57, TOY-0001 is CONFIRMED via PRT-0044 × 12 (both sources flagged), and 33 designs escalate from POSSIBLE to CONFIRMED | MUST |
| T13 | flag SUP-032, finisher FIN-001 | 11 C (40.35 % revenue, 24,315,852 units) / 4 P (5.29 %) / 21 Clear; denominator 348,827,556,340¢ | SHOULD |
| T14 | flag SUP-032, clear it | 305 CLEAR; history has 1 row (status cleared, cleared_at set) | MUST |
| T15 | flag SUP-032 twice | second insert violates ux_flag_active → API 409; after clearing, re-flagging succeeds and history has 2 rows | MUST |
| T16 | seed, flag SUP-032, `seed --force`, then `seed` (no --force) | catalogue rows are identical before and after the forced run; flag still active; exposure still 58/53/194; last run is `skipped_unchanged` | MUST |
| T17 | factory flag FAC-0147 (SUP-032) | 21 CONFIRMED / 34 POSSIBLE / 250 CLEAR offerings | COULD |
| T18 | flag all 50 suppliers | 305 CONFIRMED | SHOULD |
| T19 | synthetic tmp CSVs: a BOM row with qty 0; a BOM row with unknown PRT-9999; a parts row whose supplier ≠ its factory's supplier; a toy row with blank finisher_id | 4 rejects with codes BAD_NUMBER, UNKNOWN_REFERENCE, PART_SUPPLIER_FACTORY_MISMATCH, MISSING_REQUIRED; other rows load; status `succeeded_with_issues` | SHOULD |
| T20 | SQL status query vs Python `compute_exposure` for flags {SUP-032}, {SUP-028, SUP-012}, {SUP-046} | identical status for every offering | COULD |

---

## 7. Priorities, out of scope, next steps

**MUST:** the catalogue schema (§2.1); `supplier_flag` with supplier scope, history and the active-unique index; the seed with reject rules and idempotent rebuild that preserves flags; compute-on-read exposure with CONFIRMED / POSSIBLE / CLEAR and full traces; units and revenue per offering; finisher selector filtering; tests T1, T3–T10, T12, T14–T16.
**SHOULD:** `ingestion_run` + `data_issue` and the data-quality panel; revenue share and per-finisher rollups; per-supplier "would affect" counts; `raised_by_finisher_id`; `v_part_source`; auto-seed on startup; T2, T11, T13, T18, T19.
**COULD:** factory-scoped flags (T17); flagged part cost metric; what-if preview before flagging; memoised exposure; T20.

**Out of scope / next steps:**
1. **Lot-level traceability.** Record which part_source actually went into each production batch. That turns POSSIBLE into CONFIRMED or CLEAR, and it is the real fix for dual sourcing.
2. Effective dating on `part_source` and on `finisher_toy` (sources change over time; flags should apply only to the dates in question).
3. Retailers and orders, to model the halt itself and compute order-level impact. Recall workflow states per toy (`recall_planned` → `recalled`).
4. Tier-2 materials (basic materials → part suppliers), which makes the trace a recursive graph. A recursive CTE or graph store would then be justified.
5. Multi-tenancy: per-finisher catalogues, a shared supplier registry and flag visibility rules. Evidence attachments and a review state on flags.
6. Cost data reconciliation with the data owner (C4) before any margin or recall-cost estimate.
7. Postgres for concurrent writers; nothing in this schema is SQLite-specific except the PRAGMAs (partial and expression indexes exist in Postgres too).
