# 04 — Reconciled spec (single source of truth)

This file wins over 01–03 wherever they disagree. 01–03 stay unedited as the record of each proposal and
are referenced for detail (rationale, copy, wireframes) that is unchanged here.
Every number below was recomputed from `data/raw/*.csv` (`python3 -I`, csv module, `utf-8-sig`, `newline=""`)
with the status rule in §5.

Tags: **MUST** (~2h45m of build + 10 min README = 2h55m, §7), **SHOULD** (only if ahead of schedule, in the order listed in §7; anything not built goes in the README under "Planned, not built"), **COULD** (stretch, README "next steps").

---

## 1. Decision log

| # | Conflict | Options (spec) | Decision | Rationale |
|---|---|---|---|---|
| D1 | Toy addressing | integer surrogate `/toys/{id}` (02) · composite `(finisher_id, toy_id)` (01, 03) | **Composite natural key.** API `/api/finishers/{finisher_id}/toys/{toy_id}`. UI `/f/$finisherId/toys/$toyId`. No surrogate. | The surrogate in 02 is CSV row order, so it is only stable while the file is unchanged. The composite key is what the data actually means (a finisher's listing of a design), it survives re-seeds, and it maps 1:1 onto the UI route. |
| D2 | Toy table shape | one row per CSV row (02) · `toy` (design + BOM) + `finisher_toy` (offering) (01) | **`toy` + `finisher_toy`** (01 §1b). BOM hangs off `toy`. The engine computes per design and fans out to offerings. | The BOM keys on toy_id only, so the design is the real owner. This is the same shape as `part` + `part_source`, so the model is consistent. 02's engine already computes per code and fans out (02 §4.2 step 3), so nothing in the engine changes. |
| D3 | Re-flag an active supplier | 200 `changed=false` (02) · 409 (01, 03) | **409 `SUPPLIER_ALREADY_FLAGGED`.** Clearing a supplier with no active flag returns **409 `SUPPLIER_NOT_FLAGGED`**. Both return the plain `FlagOut`. There is no `changed` field and no embedded summary. | One rule. **Flag:** look up supplier and (if given) finisher first (→ 404), then insert; only an IntegrityError whose message contains `UNIQUE constraint failed: supplier_flag.supplier_id` maps to 409 (any other IntegrityError re-raises → 500), so the partial index also covers the race. **Clear:** supplier check (→ 404), then one conditional `UPDATE supplier_flag SET status='cleared', cleared_at=…, clear_note=… WHERE supplier_id=:sid AND status='active' RETURNING *`; no row → 409, which is race-free without an index. The UI never offers the action in that state, so a 409 is a real conflict and not a retry. Dropping `changed`/`summary` removes a response shape, because the UI invalidates and refetches anyway. |
| D4 | Finisher scope (UI) | `?finisher=` with an "All finishers" default (01) · path segment (03) | **Path segment `/f/$finisherId/...`** (03 §2). `/` redirects to the last-used finisher or FIN-001. There is **no "All finishers" view** in MUST. | Shareable URLs, unambiguous toy routes, and one code path. The persona is one finisher. The platform-wide view is admin-ish and goes to COULD. |
| D5 | Finisher scope (API) | optional `finisher_id` query, absent = platform-wide (02) · mixed path and query (03) | **Every finisher-scoped read is under `/api/finishers/{finisher_id}/…`** (toys, toy detail, summary, suppliers, supplier detail, flag preview). **Global writes and global reads are top-level** (`/api/finishers`, `/api/suppliers/{id}/flag`, `/api/suppliers/{id}/flag/clear`, `/api/data-quality`). | One scoping mechanism, validated by one path dependency (unknown → 404). There is no "absent means everything" branch to build or test. The global flag path signals that **flags are global** (all three specs agree on that). API paths mirror UI routes. |
| D6 | Money | int cents (01) · float USD (02, 03) | **Integer cents in the DB *and* on the wire** (`*_cents` fields). The frontend formats with `cents / 100` in `lib/format.ts` only. | Exact, with no float drift. The largest value (platform revenue 2,774,879,250,475¢) is far below 2^53, so JS numbers are safe. The suffix makes the unit self-documenting in generated types. |
| D7 | Cost / margin metrics | `flagged_part_cost` COULD (01) · `unit_cost_usd` on sources (02, 03) | **No cost aggregate or margin anywhere.** `unit_cost_cents` is shown per source only (SHOULD), labelled "unit cost (as supplied)". The README states the caveat. | Σ(qty × cheapest cost) exceeds the retail price for **all 305** offerings (3.9×–155.2×, median 16.6×; 01 C4). Any derived cost figure would be nonsense. |
| D8 | Pagination / sort / search | `Page{items,total,limit,offset}` + `sort=-field` + `q` + `status` (02) · client-side, no paging (03) | **No server paging, sort params or search.** Lists return plain JSON arrays in a fixed default order (status severity, then revenue desc; suppliers by name). Filtering, sort and search happen client-side and live in the UI URL. | ≤ 42 toys per finisher and 50 suppliers. Server paging is untested code that no screen uses. Next step if catalogues grow. |
| D9 | Toy detail payload | `bom` tree + flat `trace` paths (02) · `bom` only, tree UI (03) | **`bom` only**: each line carries its line `status` and all `sources`, each with `flagged` / `flag_id`. Trace = the lines with `status != CLEAR`. | One representation and no duplication. The UI tree (03 §2.3) renders it directly, and a flat path list is a client-side `flatMap` if ever needed. |
| D10 | Recall list `/exposure/toys` | MUST (02) · unused (03) | **Cut to COULD** (as the CSV export). | The toys list filtered to Confirmed/Possible is the recall list. |
| D11 | Flag preview | `GET /exposure/preview?flag=&clear=` SHOULD (02) · `GET /suppliers/{sid}/flag-preview` MUST (03) | **`GET /api/finishers/{fid}/suppliers/{sid}/flag-preview`, SHOULD (first SHOULD item).** It returns before/after totals plus changed toys. Multi-supplier what-if is COULD. | It doesn't fit inside the MUST budget (§7). The MUST flag dialog is reason-only, and the supplier panel shows the resulting Confirmed/Possible counts right after the flag, read from `summary.flagged_suppliers` (§6.2). The engine is pure, so preview is about 10 lines once the rest exists. |
| D12 | Flag history | separate `GET /suppliers/{sid}/flags` returning `FlagOut[]` (02) · `{action,text,at}[]` (03) | **Embedded in supplier detail as `flags: FlagOut[]`** (newest first). The UI renders an episode as a "Flagged" row plus an optional "Cleared" row. | One fewer endpoint and query key. Episodes are the stored shape (01 §2.2). |
| D13 | Clear endpoint | `POST …/flag/clear {note}` SHOULD (02) · `POST …/clear {note}` MUST (03) | **`POST /api/suppliers/{sid}/flag/clear` with body `{clear_note}`, MUST.** | It makes the demo repeatable and costs about 8 minutes across both layers. The field name matches the stored column. |
| D14 | Flag columns | `created_at`, `raised_by_finisher_id`, `note`, nullable `factory_id` (01) · `flagged_at`, `flagged_by_finisher_id` (02) | **`flagged_at`, `flagged_by_finisher_id` (MUST — nullable, attribution only; it is in the MUST `FlagCreate` and the UI always sends it), no `note`, no `factory_id`.** Unique index on `(supplier_id) WHERE status='active'`. | The assignment says to flag a *supplier*. Factory scope is a next step, and a nullable column we never write is speculative schema. |
| D15 | Reason / note length | 3–500 (01) · 3–2000 (02) · ≥5 non-space chars, counter /500 (03) | **5–500 chars after strip**, for both `reason` and `clear_note`. | Matches the UI copy and counter. |
| D16 | Seed behaviour | hash-skip, `ingestion_run`, reject-and-continue, flags preserved (01) · `db reset` wipes everything, no auto-seed (02) | **MUST:** `fairtoy seed` replaces the catalogue in one transaction (`defer_foreign_keys`) and **keeps flags**. Structural problems fail fast: missing file or header, conflicting names on dedupe, FK violation at commit. The app **auto-seeds on startup if the catalogue is empty**. `fairtoy reset` deletes the DB file (flags too). **SHOULD:** `data_issue` table + data-quality page. **COULD:** hash-skip, `ingestion_run`, per-row reject codes (01 T19), orphan-flag check. | Today's data has 0 rejects (01 §3.2), so reject-and-continue is untested machinery. Failing loudly is honest. Keeping flags across a re-seed is cheap and is the defensible audit behaviour. |
| D17 | Backend layering | routers → services → repositories → domain (02 §1) | **Flattened:** `api/` (routes, schemas, errors) → `services.py` → ORM. Only `domain/exposure.py` stays pure (no SQLAlchemy). | Three layers is ceremony for about 10 endpoints. The pure engine is the part that earns its isolation (unit tests, preview). |
| D18 | Engine implementation | SQL Q1 + Python aggregation (01 §4.4) · in-memory graph + pure function (02 §4.2) | **02's in-memory graph**: BOM keyed by `toy_id` (design), offerings keyed by `(finisher_id, toy_id)`. The graph is loaded once per process after seed. Flags are read fresh on every request. No exposure is materialised. The graph only reloads on API restart (§5.2). | Pure, DB-free unit tests, and the same function serves preview. About 11k dict operations, under 10 ms. The 01 SQL query is kept as a COULD cross-check (01 T20). |
| D19 | Error shape | `{error:{code,message,details}}` (02) · `ApiError{status, detail}` (03) | **02's envelope** for every non-2xx, including re-shaped 422s. The frontend `ApiError` = `{status, code, message}` parsed from `body.error`. | One shape, and machine-readable codes. |
| D20 | Types contract | openapi-typescript + openapi-fetch + committed snapshot (02) · hand-written `types.ts` (03) | **MUST:** `npm run gen:api` = `openapi-typescript http://localhost:8000/openapi.json -o src/api/schema.d.ts`. `types.ts` only re-exports aliases (`type ToyRow = components['schemas']['ToyRow']`). Plain `fetch` wrapper, no openapi-fetch. **SHOULD:** a committed `backend/openapi.json` plus a pytest that checks it is up to date. | Generated types make "frontend consumes exactly what backend returns" mechanical. Fallback if it fights: hand-write TS interfaces in `types.ts` mirroring the §4.2 Pydantic classes (same names and fields). |
| D21 | API base / CORS | CORS + Vite proxy (02) · `VITE_API_URL=http://localhost:8000/api` (03) | **Vite `server.proxy` `/api → http://localhost:8000`.** The client base is `/api`. CORS for `localhost:5173` is also on (one line). | The browser is same-origin in dev, with no env var to set. |
| D22 | Data-quality payload | per-issue rows (02) · grouped `{code,severity,title,explanation,count,rows}` (03) · codes (01 §3.3) | **Grouped by code**: `{code, severity, title, explanation, count, entity, entity_ids, messages}`. Codes are 01's. The backend owns `title` and `explanation` per code. `entity_ids` holds only non-NULL ids; aggregate issues (e.g. BOM_COST_EXCEEDS_PRICE, one row, NULL entity_id) carry their stats in `messages`. | Lets the page render generically (03 §2.7: title, count, explanation, then ids or messages). 02's code names (`DUPLICATE_PART_ID_DUAL_SOURCED`, …) are dropped. |
| D23 | Path-id patterns | regex `Path(pattern=)`: 422 for malformed, 404 for unknown (02) | **SHOULD.** MUST: an unknown or malformed id → 404. | Nice, but no screen depends on it. |
| D24 | `/finishers` payload | + `status_counts` (02) · id/name/country (03) | `{finisher_id, finisher_name, hq_country, toy_count}`. `status_counts` is COULD. | The picker needs nothing more. |
| D25 | Dashboard "top exposed toys" order | wireframe shows Tidal Camp first (03 §2.1) | Server order (status severity, then revenue desc): `toys.filter(t => t.status !== 'CLEAR').slice(0, 5)`, headed "Most exposed toys (Confirmed first, then revenue)"; empty state "No exposed toys" when none. | Same ordering everywhere, and the heading says what the order is. |
| D26 | Backend framework | FastAPI (02) | **Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2.0 (sync) + SQLite, served by uvicorn, deps via uv, tests with pytest + `TestClient`.** | Required by the brief (Python API). FastAPI gives typed request/response models and the OpenAPI document that D20 generates frontend types from. Sync SQLAlchemy: SQLite and a sub-10 ms engine make async pure ceremony. |
| D27 | Frontend data + routing + tables | TanStack Query + React Router + hand-built tables + CSS Modules (03 §0) | **TanStack family:** Query v5 (server state), **Router** (code-based route tree in `router.tsx`, typed `$finisherId`/`$toyId`/`$supplierId` params, `validateSearch` with zod for `status`/`q`/`sort`), **Table** v8 (headless sort/filter/global search for the client-side lists of D8). | One vendor, typed end to end: route params and search params are type-checked, and URL-held filters (D8) are validated instead of hand-parsed. TanStack Table is what shadcn's Data Table recipe is built on, so sort/filter UI comes nearly free. Code-based routes over file-based: ~10 routes, no codegen plugin to explain. |
| D28 | Design system | CSS Modules + colour variables + native `<dialog>` (03 §0, §5) | **shadcn/ui** (Radix primitives + Tailwind CSS v4) with `lucide-react` icons and `sonner` toasts. Components: Button, Card, Badge, Table, Input, Dialog, Select, Textarea, Label, ToggleGroup, Collapsible, Tooltip, Skeleton, Alert, Separator, Sonner. Flag and Clear are both `Dialog` + `<form onSubmit>` + `<Button type="submit">` (not AlertDialog, whose Action auto-closes and would lose the note, pending and error states). | Looks polished out of the box and the components are copied into the repo, so they are ours to read and defend (no opaque runtime dependency). Radix handles focus trap, `aria-*`, portal and Esc for dialogs; the few props we still set are listed in §6.0. Status colours become three semantic tokens (`--status-confirmed/possible/clear`) in `index.css`, always paired with an icon + text (03 §5 colour-blind rule still holds). |
| D29 | What the finisher sees right after a flag | dashboard of status cards (03 §2.1) | **Response plan page** at `/f/$finisherId`, backed by `GET /finishers/{fid}/action-plan` (MUST, added after the first build). Retailers halt **all** of a finisher's orders until confirmed toys are recalled, so the page answers three first-hour decisions in order: **1. Recall** the Confirmed toys (certain, and what lifts the halt). **2. Check purchase records** for the parts behind Possible toys, grouped by part, so one check settles every toy using it (FIN-004 + SUP-011: 1 part, PRT-0028, settles all 3). **3. Re-source** every affected part: switch to a clean source already on record, or find a new supplier (FIN-004 + SUP-011: 2 can switch, 8 can't). Clear toys carry on. | One flag can mark most of a finisher's catalogue. A list of affected toys says *what* is affected but not *what to do*. Grouping by part turns dozens of toys into a handful of decisions. Computed by the same pure engine; no new state. |
| D30 | Long lists | client-side, everything at once (D8) | **Client-side pagination**, 15 rows a page, page in the URL (`page`), for the toys and suppliers lists; any filter or sort change returns to page 1 and an out-of-range page is clamped. Step tables in the response plan page at 10 rows. Lists inside a page (a supplier's toys, a part's toys) use "Show N more". | At most 42 toys per finisher and 50 suppliers, so the server still returns whole lists (one request, instant filter/sort). Pagination keeps each screen scannable. Server paging stays a next step for larger catalogues. |
| D31 | What to suggest when a flagged part must be re-sourced | "find a new supplier" (D29) | Each affected part in the response plan carries ranked `alternatives` (unflagged suppliers only, one row per supplier): **same_part** = another source of the same part_id already on record (switch, no requalification) first; then **same_type** = suppliers making a part with the same `part_name` under their own part_id. Within same_type: suppliers this finisher already buys from first (existing relationship), then closest unit cost to the flagged source. UI: a one-line "Suggested next move" per part plus "Compare N options". | The data has no compatibility or capacity data, so part name is the only defensible similarity signal (every part type has 14 to 24 makers). The UI says plainly that same_type needs qualification. Unit cost is shown raw for comparison only (D7). |
| D32 | Who owns a flag | global flag, anyone clears (D3) | **Lifecycle reported -> verified -> cleared.** Reporter required; verify by a different finisher; an unverified report can be retracted only by its reporter; a verified flag is cleared by two finishers (request, then confirm by another). Both reported and verified count for exposure. Enforced with conditional updates. | A flag is an allegation that changes every finisher's catalogue; one finisher must not be able to apply and remove it alone. No auth, so this models the rule rather than securing it. |
| D33 | Factory moves to another supplier id | flag on supplier id only | **Flags capture the supplier's factories at report time** (`flag_factory`); the engine covers flagged suppliers OR captured factories, and attributes the hit to the flag. Seeding reports moved/removed/new factories and every toy status change. | Otherwise a re-registration silently turns Confirmed toys Clear. |
| D34 | Sister companies | not modelled | **Name minus last word** groups 14 sets of suppliers (incl. the brief's Keyuan and Aequs). Shown, reportable together, flagged as a risk on the plan, excluded from replacement suggestions. Heuristic isolated in `group_key`. | Re-sourcing to a sister company of a flagged supplier is not remediation. |
| D35 | Preview and retailers | own catalogue only; no export | Preview lists every other finisher's catalogue it changes; the Response plan has a retailer notice (text + CSV) and says when the recall is most of the catalogue. | The flag's reach and the message to retailers are what the finisher handles in the first hour. |
| D36 | Database portability and reloads | SQLite-only constructs; restart after seed | Partial index declared for SQLite and PostgreSQL; deferrable FKs + `SET CONSTRAINTS ALL DEFERRED`; constraint errors recognised by SQLSTATE/constraint name on PostgreSQL. Schema version in `meta`; transactional migration from v1 (SQLite DDL made transactional). `catalogue_version` bumped per seed; the API reloads on the next request. Suite runs on both (`make test-postgres`). | A 500 on PostgreSQL when re-flagging, and stale toys after a seed. |
| D37 | Backend layering | routes -> services -> ORM, repositories layer cut (D17) | **routes -> service -> repository.** Repositories (`repositories/`) own every query, write and transaction and translate database errors into domain errors; they return plain records (`domain/records.py`). The service holds business rules only and imports no SQLAlchemy, models or `db`. Composition lives in `api/deps.py`. Enforced by `tests/test_architecture.py`. | D17 traded the layer away for build time; with a flag lifecycle, snapshots, migrations and two databases, keeping data access in one place is what keeps the business rules readable and testable. Reverses D17. |

---

## 2. Corrections (every wrong number found; everything not listed was verified correct)

| Claim | Spec | Wrong value | Correct value |
|---|---|---|---|
| factories row count (`/health`, data-quality `source_files`) | 02 §3.1, §3.11, §7.4 | 231 | **232** (factories.csv has no trailing newline; 01 C1) |
| `toys` table / loaded count | 02 §3.1, §3.11 | `toys: 305`, `loaded.toy: 305` | **toy 300 designs, finisher_toy 305 offerings** (D2) |
| TOY-0220 Marble Rover (FIN-004) BOM size | 03 §2.3 | 34 parts ("3 of 34", "All other parts (31)") | **41 parts** → "3 of 41", "All other parts (38)" |
| Suppliers used by Arbor & Finch (FIN-004) | 03 §2.4 | 31 | **49** (only SUP-038 is unused) |
| Anhui Manufacturing (SUP-040) "Your toys" for FIN-004 | 03 §2.4 | 25 | **28** |
| MUST test T11 inputs | 03 §7 | dollars (`fmtUSD(21.56)`) | **cents**: see §6.3 (D6) |
| Dashboard top exposed toy, FIN-004 + SUP-011 | 03 §2.1 | Tidal Camp TOY-0192 listed first | Order by status, then revenue: **Echo Skiff TOY-0119 ($246.2M), Comet Ranger TOY-0244, Coral Pony TOY-0064, Marble Robot TOY-0218, Copper Cottage TOY-0160**. Tidal Camp is #7. By revenue alone, the top exposed toy is Tidal Cottage TOY-0011, POSSIBLE, $253.4M. |
| "SUP-011 touches 176 of 305 toy rows" (cited in the reconciliation brief) | not in 03 | 176 vs 02's 179 | **Both are true, in different units:** 179 of 305 **offerings** (158 C + 21 P) and **176 of 300 designs** (156 C + 20 P). Always report offerings, with designs secondary (01 §1b). |
| T12: "TOY-0001 is CONFIRMED via PRT-0044 × 12 (both sources flagged)" | 01 §6 | lists only PRT-0044 | **Two CONFIRMED lines: PRT-0374 wheel × 6 (sole source SUP-012) and PRT-0044 zip fastener × 12 (SUP-028 + SUP-012).** SUP-012 alone already confirms TOY-0001, so this is not a clean test of the "all sources flagged" rule. Use TOY-0093 (§5.3 X7) for that. Counts 121/42/142 → 231/17/57 and the 33 escalated designs are correct. |
| Default sort literal | 02 §3.3 | `-revenue_at_risk` vs `status,-annual_revenue_usd` (inconsistent) | Moot: sort params are cut (D8). |

Verified correct (examples): SUP-011 platform 158/21/126, FIN-003 24/4/9, FIN-004 19/3/20 (units 40.6M/7.7M/52.4M, $1.60B/$373M/$1.94B), FIN-003 toy_count 28/37, SUP-040 alone 174/28, preview SUP-011+SUP-040 FIN-003 33/2/2; SUP-032 58/53/194 (designs 58/52/190) with per-finisher splits; SUP-046 53/0/252; FAC-0147 21/34/250; FIN-001 40.35 %/5.29 %; platform revenue $27,748,792,504.75; cost ratio 3.9/16.6/155.2; fan-out table 01 §4.6; issue counts 01 §3.3.

---

## 3. Data model (final)

SQLite + SQLAlchemy 2.0. Run `PRAGMA foreign_keys=ON` on every connection. Natural string PKs from the CSVs. Money is int cents.

**Timestamps:** SQLite has no time zone type and returns naive datetimes, so `flagged_at` / `cleared_at` use a small `UTCDateTime` TypeDecorator over `DateTime`: on bind `v.astimezone(UTC).replace(tzinfo=None)`, on result `v.replace(tzinfo=UTC)`. Values come from a Python-side `default=lambda: datetime.now(UTC)`, never `server_default`. Pydantic then emits `…Z`/`+00:00`; a pytest asserts it.

**Paths and app factory:** `Settings` defaults resolve from `Path(__file__)`, not the CWD: DB `<repo>/backend/var/fairtoy.db`, CSVs `<repo>/data/raw`. Before `create_engine`, `Path(db_file).parent.mkdir(parents=True, exist_ok=True)` (a fresh clone has no `var/`). `create_app(settings)` builds the engine and sessionmaker on `app.state`; `get_session` reads them from `request.app.state`; nothing is created at import time, so tests pass a temp-DB `Settings` and never touch the developer's DB. `create_all` and the auto-seed run in the lifespan only.

| Table | Columns (PK **bold**) | Notes |
|---|---|---|
| finisher | **finisher_id**, name, hq_country | 8 |
| supplier | **supplier_id**, name, hq_country | 50 (SUP-038 has no factories or parts, but is loaded and flaggable) |
| factory | **factory_id**, supplier_id FK (idx), name, address_line NULL, city NULL, country | 232; blank → NULL (6 rows) |
| part | **part_id**, part_name | 400 |
| part_source | **id** int, part_id FK, factory_id FK (idx), unit_cost_cents ≥0; UNIQUE(part_id, factory_id) | 422; the supplier is derived via factory. `parts.supplier_id` is checked against `factory.supplier_id` at seed and then dropped (01 §1e) |
| toy | **toy_id**, name | 300 designs |
| finisher_toy | **(finisher_id, toy_id)** FKs, retail_price_cents >0, units_per_year ≥0 | 305 offerings; TOY-0028/0036/0092/0108/0270 have 2 each |
| bom_line | **(toy_id, part_id)** FKs, quantity >0 | 10,463 |
| supplier_flag | **id**, supplier_id FK (idx), status `active`/`cleared`, reason, flagged_by_finisher_id NULL FK, flagged_at (UTCDateTime), cleared_at NULL (UTCDateTime), clear_note NULL; CHECK `(status='active') = (cleared_at IS NULL)`; **UNIQUE INDEX ux_flag_active ON supplier_flag(supplier_id) WHERE status='active'** | Rows are never deleted. Clear = `active→cleared`. Re-flag = new row. History is ordered `flagged_at DESC, id DESC`. |
| data_issue (SHOULD) | **id**, severity, code, entity, entity_id NULL, message | Truncated and rewritten by each seed. Aggregate issues have one row with NULL entity_id (D22) |

Seed (`fairtoy seed`, MUST): read with `csv.DictReader(open(p, encoding="utf-8-sig", newline=""))`. Strip cells, empty → None. Money uses `Decimal` → cents with ROUND_HALF_UP. Dedupe parts.csv → `part` + `part_source`, and toys.csv → `toy` + `finisher_toy`; differing names raise. In one transaction with `PRAGMA defer_foreign_keys=ON`, delete the catalogue tables and bulk insert. **`supplier_flag` is untouched.** The CLI ends by printing "Catalogue reseeded. Restart the API (make api) to load it." (the graph is cached per process, §5.2). SHOULD: emit the 01 §3.3 issue codes with the counts in §5.3 S2.

---

## 4. API contract (final)

Base `/api`. JSON is snake_case. Every list is a plain array (no envelope). Errors: `{"error": {"code": str, "message": str, "details": any|null}}`.

### 4.1 Endpoints

| # | Tag | Method | Path | Params / body | 2xx response | Errors |
|---|---|---|---|---|---|---|
| 1 | MUST | GET | `/finishers` | — | `200 Finisher[]` (by id) | — |
| 2 | MUST | GET | `/finishers/{finisher_id}/summary` | — | `200 ExposureSummary` | 404 FINISHER_NOT_FOUND |
| 3 | MUST | GET | `/finishers/{finisher_id}/toys` | — | `200 ToyRow[]` (status severity, then annual_revenue_cents desc, then toy_id) | 404 FINISHER_NOT_FOUND |
| 4 | MUST | GET | `/finishers/{finisher_id}/toys/{toy_id}` | — | `200 ToyDetail` | 404 FINISHER_NOT_FOUND, TOY_NOT_FOUND (also when this finisher doesn't sell that toy_id) |
| 5 | MUST | GET | `/finishers/{finisher_id}/suppliers` | — | `200 SupplierRow[]` (by supplier_name) | 404 FINISHER_NOT_FOUND |
| 6 | MUST | GET | `/finishers/{finisher_id}/suppliers/{supplier_id}` | — | `200 SupplierDetail` | 404 FINISHER_NOT_FOUND, SUPPLIER_NOT_FOUND |
| 7 | MUST | POST | `/suppliers/{supplier_id}/flag` | body `FlagCreate` | `201 FlagOut` | 404 SUPPLIER_NOT_FOUND, FINISHER_NOT_FOUND (bad `flagged_by_finisher_id`); 409 SUPPLIER_ALREADY_FLAGGED; 422 VALIDATION_ERROR |
| 8 | MUST | POST | `/suppliers/{supplier_id}/flag/clear` | body `FlagClear` | `200 FlagOut` (the now-cleared row) | 404 SUPPLIER_NOT_FOUND; 409 SUPPLIER_NOT_FLAGGED (no active flag); 422 |
| 9 | SHOULD | GET | `/finishers/{finisher_id}/suppliers/{supplier_id}/flag-preview` | — | `200 FlagPreview` (nothing written; if already flagged, before = after) | 404 FINISHER_NOT_FOUND, SUPPLIER_NOT_FOUND |
| 10 | SHOULD | GET | `/data-quality` | — | `200 DataQualityReport` | — |
| 14 | MUST | GET | `/finishers/{finisher_id}/action-plan` | — | `200 ActionPlan` (D29) | 404 FINISHER_NOT_FOUND |
| 11 | SHOULD | GET | `/health` | — | `200 {"status":"ok"}` | — |
| 12 | COULD | GET | `/finishers/{finisher_id}/toys.csv` | — | `text/csv`, one row per affected line × flagged source | 404 |
| 13 | COULD | GET | `/flags` | — | `200 FlagOut[]` (newest first; platform audit log) | — |

Shared error codes: 404 `FINISHER_NOT_FOUND` · `SUPPLIER_NOT_FOUND` · `TOY_NOT_FOUND`; 409 `SUPPLIER_ALREADY_FLAGGED` · `SUPPLIER_NOT_FLAGGED`; 422 `VALIDATION_ERROR` (`details` = `jsonable_encoder(exc.errors())`); 500 `INTERNAL_ERROR` (no stack trace). Request bodies use `extra="forbid"`.

Exception handlers (all emit the envelope): our domain errors; `RequestValidationError` → 422; **`starlette.exceptions.HTTPException`** → `NOT_FOUND` (unknown route), `METHOD_NOT_ALLOWED`, else `HTTP_<status>` — without it, unknown routes return Starlette's `{"detail": …}`; bare `Exception` → 500. A pytest POSTs `text/plain` and expects the 422 envelope.

### 4.2 Pydantic (`backend/src/fairtoy/api/schemas.py`) — class names are the OpenAPI schema names

```python
Status = Literal["CONFIRMED", "POSSIBLE", "CLEAR"]          # severity CONFIRMED > POSSIBLE > CLEAR
NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]

class Finisher(BaseModel):  finisher_id: str; finisher_name: str; hq_country: str; toy_count: int

class FlagOut(BaseModel):
    id: int; supplier_id: str; status: Literal["active", "cleared"]; reason: str
    flagged_by_finisher_id: str | None; flagged_at: datetime
    cleared_at: datetime | None; clear_note: str | None
class FlagCreate(BaseModel):  model_config = ConfigDict(extra="forbid"); reason: NonBlank; flagged_by_finisher_id: str | None = None
class FlagClear(BaseModel):   model_config = ConfigDict(extra="forbid"); clear_note: NonBlank

class StatusBucket(BaseModel):  toys: int; units_per_year: int; annual_revenue_cents: int
class FlaggedSupplierImpact(BaseModel):
    supplier_id: str; supplier_name: str; flag: FlagOut
    confirmed_toys: int   # this finisher's toys with ≥1 CONFIRMED line that has a flagged source from this supplier
    possible_toys: int    # toys with ≥1 affected line through this supplier, none CONFIRMED through it
class ExposureSummary(BaseModel):
    finisher_id: str; toy_count: int; total_annual_revenue_cents: int
    flagged_supplier_count: int                 # global count of active flags
    by_status: dict[Status, StatusBucket]       # always all 3 keys
    flagged_suppliers: list[FlaggedSupplierImpact]   # every active flag, sorted by confirmed_toys desc

class ToyRow(BaseModel):
    finisher_id: str; toy_id: str; toy_name: str
    retail_price_cents: int; units_per_year: int; annual_revenue_cents: int  # price × units
    part_count: int; affected_part_count: int; status: Status
    flagged_supplier_ids: list[str]             # suppliers behind affected lines, sorted; [] if CLEAR
    shared_with_finisher_ids: list[str]         # other finishers selling the same toy_id (same BOM)

class Source(BaseModel):
    supplier_id: str; supplier_name: str
    factory_id: str; factory_name: str; address_line: str | None; city: str | None; country: str
    unit_cost_cents: int                        # raw, "as supplied"; never aggregated (D7)
    flagged: bool; flag_id: int | None
class BomLine(BaseModel):
    part_id: str; part_name: str; quantity: int
    status: Status                              # line: all sources flagged / some / none
    sources: list[Source]                       # ALL sources (flagged first)
class ToyDetail(ToyRow):  bom: list[BomLine]    # sorted CONFIRMED, POSSIBLE, CLEAR, then part_id

class Factory(BaseModel):  factory_id: str; factory_name: str; address_line: str | None; city: str | None; country: str
class SourceRef(BaseModel): supplier_id: str; supplier_name: str; factory_id: str
class SupplierPart(BaseModel):
    part_id: str; part_name: str; factory_id: str; unit_cost_cents: int
    other_sources: list[SourceRef]              # [] = single-sourced (flagging → CONFIRMED)
class SupplierToy(BaseModel):  toy_id: str; toy_name: str; status: Status; via_part_ids: list[str]
    # status = the toy's OVERALL current status (may come from another flagged supplier);
    # never tally it for per-supplier counts — use ExposureSummary.flagged_suppliers (§6.2)
class SupplierRow(BaseModel):
    supplier_id: str; supplier_name: str; hq_country: str
    factory_count: int; part_count: int         # distinct part_ids sourced from it
    finisher_toy_count: int                     # this finisher's toys whose BOM uses any of its parts
    active_flag: FlagOut | None
class SupplierDetail(SupplierRow):
    factories: list[Factory]; parts: list[SupplierPart]
    toys: list[SupplierToy]                     # finisher-scoped, same order as /toys
    flags: list[FlagOut]                        # history, newest first

class ToyChange(BaseModel):  toy_id: str; toy_name: str; from_status: Status; to_status: Status; annual_revenue_cents: int
class FlagPreview(BaseModel):
    finisher_id: str; supplier_id: str
    before: dict[Status, StatusBucket]; after: dict[Status, StatusBucket]
    changed_toys: list[ToyChange]               # status changed only; sorted to_status severity, then revenue desc

class DataQualityIssue(BaseModel):
    code: str; severity: Literal["error", "warning", "info"]; title: str; explanation: str
    entity: str; count: int
    entity_ids: list[str]                       # non-NULL entity_id only
    messages: list[str]                         # e.g. BOM_COST_EXCEEDS_PRICE: "Unit costs exceed retail price for all 305 offerings (3.9×–155.2×, median 16.6×)"
class DataQualityReport(BaseModel):  issues: list[DataQualityIssue]   # severity, then code

class ErrorBody(BaseModel):  code: str; message: str; details: Any = None
class ErrorResponse(BaseModel):  error: ErrorBody   # declared in responses={404:…,409:…,422:…}
```
`generate_unique_id_function=lambda r: r.name` gives operation ids such as `list_toys` and `flag_supplier`.

### 4.3 TypeScript (`web/src/api/types.ts`) — aliases over generated `schema.d.ts`
```ts
import type { components } from './schema';
type S = components['schemas'];
export type Status = ToyRow['status'];            // 'CONFIRMED' | 'POSSIBLE' | 'CLEAR'
export type Finisher = S['Finisher'];      export type ExposureSummary = S['ExposureSummary'];
export type ToyRow = S['ToyRow'];          export type ToyDetail = S['ToyDetail'];
export type BomLine = S['BomLine'];        export type Source = S['Source'];
export type SupplierRow = S['SupplierRow']; export type SupplierDetail = S['SupplierDetail'];
export type FlagOut = S['FlagOut'];        export type FlagPreview = S['FlagPreview'];
export type DataQualityReport = S['DataQualityReport'];
// no constructor parameter properties: the Vite react-ts template sets erasableSyntaxOnly
export class ApiError extends Error {
  readonly status: number; readonly code: string;
  constructor(status: number, code: string, message: string) {
    super(message); this.name = 'ApiError'; this.status = status; this.code = code;
  }
}
```
`client.ts` exposes `get(path)` and `post(path, body)`; `post` sends `headers: {'Content-Type': 'application/json'}` and `JSON.stringify(body)`. On a non-ok response it reads `await res.text()` and tries `JSON.parse`:
- `body.error` present → `ApiError(res.status, error.code, error.message)`.
- no envelope and `status >= 500` (Vite's proxy returns an empty 500/502 when the backend is down) → `ApiError(0, 'NETWORK', "Can't reach the FairToy API at localhost:8000. Is the backend running?")`.
- otherwise → `ApiError(res.status, 'HTTP_' + res.status, res.statusText)`.
A rejected `fetch` is also `NETWORK`. One MSW test returns a 502 with an empty body and expects the NETWORK copy.

---

## 5. Exposure algorithm (final) and fixtures

### 5.1 Rule
Flagged set **F** = supplier ids with an `active` flag. For part *p* with sources *S(p)* (1 or 2), *k* = number of sources whose supplier ∈ F:
- line **CONFIRMED** if k ≥ 1 and k = |S(p)|; **POSSIBLE** if 1 ≤ k < |S(p)|; otherwise unaffected (line status `CLEAR`).
- toy (design) status = worst line status, so all offerings of a design share it. Exposure is **reported per offering**. CONFIRMED and POSSIBLE totals are **never summed** into one headline.
- impact: `units_per_year`, `annual_revenue_cents = retail_price_cents × units_per_year`. Quantity is shown but never weights status (business rule: the whole toy halts).

### 5.2 Implementation
`domain/exposure.py` (pure, from 02 §4.1–4.2, with `Graph.toys` keyed by `(finisher_id, toy_id)` and money in cents):
`compute_exposure(graph, flagged: frozenset[str]) -> dict[tuple[str,str], ToyExposure]`, where `ToyExposure = (status, hits: tuple[Hit])` and `Hit = (part_id, qty, line_status, flagged_sources)`. The cost is O(sources + BOM lines + offerings). The graph is loaded lazily into `app.state` and stays unchanged until restart; reseeding while the API runs needs a restart (the seed CLI says so, and the README run steps too). Services look up offerings with `exposure.get(key)` and return 404 TOY_NOT_FOUND on a miss, never a KeyError 500. Flags are queried per request. Summary, toys, detail, supplier counts and preview all call this one function. Preview = `compute(F)` vs `compute(F ∪ {sid})`.

### 5.3 Fixtures (all verified against the CSVs)

**Engine unit tests (pure, MUST):** 02 §7.2 cases 1–8 (mini-graph: A sole S1, B dual S1/S2, C sole S3), with case 5 restated for composite keys: offerings `('F1','T5')` and `('F2','T5')` share design T5's BOM and are both POSSIBLE with equal hits (one Hit per affected line).

**Seed (data) tests:**

| ID | Tag | Setup | Expected |
|---|---|---|---|
| S1 | MUST | seed | finisher 8, supplier 50, factory 232, part 400, part_source 422, toy 300, finisher_toy 305, bom_line 10,463 |
| S2 | SHOULD | seed | issues SUPPLIER_WITHOUT_FACTORIES 1 (SUP-038), FACTORY_ADDRESS_MISSING 6 (FAC-0032, -0035, -0037, -0131, -0135, -0197), DUAL_SOURCED_PART 22, SHARED_TOY_DESIGN 5, FACTORY_WITHOUT_PARTS 46, DUPLICATE_FACTORY_NAME 26, BOM_COST_EXCEEDS_PRICE 1 (305 toys, ratio 3.9 / 16.6 / 155.2) |
| S3 | MUST | seed | PRT-0028 sources {SUP-011/FAC-0051 610¢, SUP-040/FAC-0185 741¢}; TOY-0036 offerings FIN-008 (1194¢, 3,990,473) and FIN-004 (1234¢, 2,371,792), one 28-line BOM; FAC-0032 address_line and city are NULL |
| S4 | MUST | seed, flag SUP-032, seed again | catalogue counts unchanged; the flag is still active; exposure 58/53/194 |

**Exposure via API (real seeded data). Counts are offerings C / P / CLEAR:**

| ID | Tag | Active flags | Expected |
|---|---|---|---|
| X1 | MUST | none | every finisher summary is all CLEAR; Σ toy_count = 305 |
| X2 | MUST | SUP-038 | 201; all CLEAR (no parts) |
| X3 | MUST | SUP-011 | platform (Σ over 8 summaries) **158 / 21 / 126**; designs 156/20/124; 179 offerings touched; C revenue 1,386,661,941,045¢, P 220,978,443,588¢; C units 303,062,100, P 43,790,152 |
| X4 | MUST | SUP-011 | `FIN-003` summary **24 / 4 / 9**; units 33,855,167 / 10,502,223 / 15,678,971; revenue 143,371,223,269¢ / 80,487,709,906¢ / 95,438,065,966¢; supplier row SUP-011: finisher_toy_count 28, factory_count 6, part_count 10 (8 single-sourced) |
| X5 | MUST | SUP-011 | `FIN-004` summary **19 / 3 / 20**; units 40,586,323 / 7,728,271 / 52,374,858; revenue 160,331,886,390¢ / 37,341,012,322¢ / 193,613,365,273¢; `flagged_suppliers[0]` = SUP-011, confirmed_toys 19, possible_toys 3; SUP-011 finisher_toy_count 22; 49 of 50 suppliers have finisher_toy_count > 0 |
| X6 | MUST | SUP-011 | FIN-003/TOY-0122 Cobalt Cottage CONFIRMED, 49 parts; affected lines PRT-0060 soft filling ×3 CONFIRMED (sole source FAC-0049 Penang, 366¢) and PRT-0028 LED array ×1 POSSIBLE (sources FAC-0051 flagged, SUP-040/FAC-0185 not flagged) |
| X7 | MUST | SUP-011, then also SUP-040 | FIN-003/TOY-0093 Coral Rover (7930¢, 3,973,041, 23 parts) POSSIBLE via PRT-0028 ×7 only → **CONFIRMED** once SUP-040 is also flagged, and the PRT-0028 **line** status is CONFIRMED (both sources flagged; canonical test of the rule — assert the line, not only the toy). FIN-003 summary then 33 / 2 / 2 |
| X8 | MUST | SUP-011 | shared design: TOY-0092 Comet Fort is POSSIBLE for **both** FIN-004 (1236¢, 1,879,122) and FIN-001 (1227¢, 860,078) via PRT-0028 ×5; FIN-004 row has `shared_with_finisher_ids = ["FIN-001"]` |
| X9 | SHOULD | SUP-011 | FIN-004/TOY-0220 Marble Rover CONFIRMED, 41 parts, affected_part_count 3: PRT-0039 electronic module ×8 C (FAC-0051), PRT-0060 ×1 C (FAC-0049), PRT-0269 hair fibre ×1 P (FAC-0052 Gaziantep flagged / SUP-010 Pacific Plastics FAC-0046 Coimbatore 352¢ not flagged) |
| X10 | SHOULD | SUP-011 | FIN-003/TOY-0052 Comet Digger CONFIRMED: PRT-0375 ×1 C, PRT-0269 ×10 P, PRT-0028 ×9 P |
| X11 | SHOULD | SUP-011 | FIN-004 `/toys` first five: TOY-0119, TOY-0244, TOY-0064, TOY-0218, TOY-0160 (all CONFIRMED) |
| X12 | SHOULD | SUP-032 | platform 58 / 53 / 194 (designs 58/52/190); revenue C 613,596,555,011¢, P 347,683,152,633¢; FIN-001 11 / 4 / 21, C revenue 140,753,725,272¢ of 348,827,556,340¢ (40.35 %) |
| X13 | SHOULD | SUP-032 | TOY-0108 Rocket Doll POSSIBLE for FIN-007 and FIN-006 via PRT-0212 ×7; FIN-002/TOY-0294 CONFIRMED, exactly 1 affected line PRT-0145 ×3 → FAC-0147 Malaysia; FIN-006/TOY-0001 POSSIBLE, PRT-0212 ×5 with SUP-032/FAC-0147 flagged and SUP-030/FAC-0142 not flagged; FIN-007/TOY-0062 CONFIRMED with PRT-0063 ×1 C, PRT-0241 ×3 C, PRT-0271 ×7 P |
| X14 | SHOULD | SUP-046 | 53 / 0 / 252 (designs 51); C revenue 465,127,226,592¢; units 97,346,183 |
| X15 | SHOULD | SUP-028, then + SUP-012 | 121 / 42 / 142 → 231 / 17 / 57; TOY-0001 POSSIBLE → CONFIRMED (PRT-0374 ×6 C and PRT-0044 ×12 C); 33 designs escalate P→C |
| X16 | SHOULD | all 50 suppliers | 305 CONFIRMED |
| X17 | SHOULD | preview, SUP-011 active, `FIN-003` + SUP-040 | before 24/4/9, after 33/2/2; TOY-0093 in `changed_toys` POSSIBLE→CONFIRMED; DB flags unchanged afterwards |

**Flag lifecycle (MUST):** F1 flag SUP-011 → 201; again → 409 SUPPLIER_ALREADY_FLAGGED, still one active row. F2 clear → 200, all summaries back to CLEAR; clear again → 409 SUPPLIER_NOT_FLAGGED. F3 flag → clear → flag → supplier detail `flags` has 2 rows, newest first. F4 reason `"   "` → 422 with the `VALIDATION_ERROR` envelope; extra body field → 422. F5 `GET /finishers/FIN-999/toys` → 404 FINISHER_NOT_FOUND; `GET /finishers/FIN-003/toys/TOY-0036` → 404 TOY_NOT_FOUND (FIN-003 doesn't sell it); `GET /api/nope` → 404 envelope `NOT_FOUND`. F6 flag response `flagged_at` ends in `Z` or `+00:00`. F7 POST flag with `text/plain` body → 422 `VALIDATION_ERROR` envelope.

**Frontend MSW fixtures** must use the values in X5, X8 and X9 (FIN-004 + SUP-011: 19/3/20, TOY-0220, TOY-0092 with FAC-0051 610¢ / FAC-0185 741¢), in cents.

---

## 6. Frontend routes → endpoints → query keys

### 6.0 Stack (supersedes 03 §0, 03 §7 setup, and the CSS/dialog/table parts of 03 §5)

| Concern | Choice |
|---|---|
| Build / language | Vite + React 19 + TypeScript (strict, template default `erasableSyntaxOnly`) |
| Server state | `@tanstack/react-query` v5 (+ devtools in dev) |
| Routing | `@tanstack/react-router` v1, code-based route tree in `web/src/router.tsx`; search params validated with `zod` (§6.1) |
| Tables | `@tanstack/react-table` v8 rendered with shadcn `Table` (sorting, column filter for status, global filter for `q`) |
| Design system | shadcn/ui (Radix + Tailwind CSS v4), `lucide-react`, `sonner` (D28 component list) |
| Status visuals | `StatusBadge`: CONFIRMED = `OctagonX` icon + "Confirmed", red; POSSIBLE = `TriangleAlert` + "Possible", amber; CLEAR = `CircleCheck` + "Clear", muted green. Tokens `--status-confirmed/possible/clear` in `:root` and `.dark`, exposed to Tailwind in `@theme inline { --color-status-confirmed: var(--status-confirmed); … }` so `text-status-confirmed` / `border-status-possible` exist. TraceTree keeps 03 §2.3 rails (solid red / dashed amber) via border utilities |
| Tests | Vitest + React Testing Library + MSW, with the TanStack harness in §6.3 |

Visual language otherwise as in 03 §5 (number formatting, a11y rules). Copy as in 03 §6 with numbers corrected per §2 and the overrides in §6.2. Where 03 names a native `<dialog>`, read shadcn `Dialog`; where it names hand-built tables, read TanStack Table + shadcn `Table`; where it names React Router APIs (`useParams`, `useSearchParams`, `<Link to>`), read the TanStack equivalents (`Route.useParams()`, `Route.useSearch()`, `<Link to params search>`).

**Table details.** The status column uses `sortingFn: (a, b, id) => RANK[a.getValue(id)] - RANK[b.getValue(id)]` with `RANK = {CLEAR: 0, POSSIBLE: 1, CONFIRMED: 2}` and `sortDescFirst: true` (the default comparator would sort alphabetically). `<TableHead aria-sort>` comes from `column.getIsSorted()`. URL `sort=col` / `sort=-col` maps to `[{id, desc}]`; no `sort` keeps server order (D8). Status filter chips are a shadcn `ToggleGroup` (buttons with `aria-pressed`).

**Dialog props** (Radix defaults don't cover 03 §2.6's rules): `onOpenChange` ignores close while the mutation `isPending`; `onEscapeKeyDown` and `onInteractOutside` call `e.preventDefault()` while pending; `onOpenAutoFocus` focuses the textarea; after success `onCloseAutoFocus` calls `preventDefault()` and focuses the panel heading (`tabIndex={-1}`).

### 6.1 Routes

Params use TanStack names: `$finisherId`, `$toyId`, `$supplierId`.

| Route | Screen | Endpoint(s) | Query key | Tag |
|---|---|---|---|---|
| `/` | redirect to last-used (localStorage) or FIN-001 | 1 | `['finishers']` | MUST |
| shell (all `/f/$finisherId/*`) | finisher select, nav, header status counts (Confirmed / Possible / Clear) | 1, 2 | `['finishers']`, `['finisher', fid, 'summary']` | MUST |
| `/f/$finisherId` (index) | Response plan (D29): halt banner, recall / check / re-source steps | 14, 2 | `['finisher', fid, 'action-plan']`, `['finisher', fid, 'summary']` | MUST |
| `/f/$finisherId/toys` | Toys list, client-side chips/search/sort | 3 | `['finisher', fid, 'toys']` | MUST |
| `/f/$finisherId/toys/$toyId` | Toy detail + trace tree | 4 | `['finisher', fid, 'toy', toyId]` | MUST |
| `/f/$finisherId/suppliers` | Suppliers list | 5 | `['finisher', fid, 'suppliers']` | MUST |
| `/f/$finisherId/suppliers/$supplierId` | Supplier detail: flag panel, factories, parts, "Your toys using this supplier", history | 6 (+2 for panel counts) | `['finisher', fid, 'supplier', sid]` | MUST (history list SHOULD) |
| (dialog) Flag | reason + submit (MUST); impact preview block (SHOULD) | 7 (+9) | mutation; preview `['flag-preview', fid, sid]` (`staleTime 0`, `gcTime 0`, `enabled: open`) | MUST/SHOULD |
| (dialog) Clear | required note | 8 | mutation | MUST |
| `/f/$finisherId/data-quality` | Data quality | 10 | `['data-quality']` (`staleTime Infinity`) | SHOULD |
| not found | `createRootRoute({notFoundComponent: NotFound})` (link home); `/f/$finisherId` also has a `notFoundComponent` for an unknown finisher (API 404) | — | — | MUST |

**Search schemas (zod, `validateSearch`):**
```ts
const toysSearch = z.object({
  status: z.enum(['affected', 'confirmed', 'possible', 'clear']).optional(), // affected = CONFIRMED ∪ POSSIBLE
  supplier: z.string().optional(),  // keeps rows whose flagged_supplier_ids includes it; shown as a removable chip
  q: z.string().optional(),
  sort: z.string().optional(),      // 'col' | '-col'
  page: z.number().int().min(1).optional(), // D30
});
const suppliersSearch = z.object({
  flag: z.enum(['flagged', 'unflagged']).optional(),
  q: z.string().optional(),
});
```

### 6.2 Behaviour

- **Invalidation.** Mutations are not optimistic (03 §4.3). On success: `await invalidateQueries({queryKey: ['finisher']})`. TanStack Query matches keys element by element, so this hits every `['finisher', …]` key for every finisher and not `['finishers']`, `['flag-preview', …]` or `['data-quality']`. The preview key sits outside that prefix on purpose, so a successful flag doesn't refetch it.
- **Flag panel counts.** The panel reads `summary.flagged_suppliers.find(s => s.supplier_id === sid)` (`confirmed_toys`, `possible_toys`) from `['finisher', fid, 'summary']`, which the shell already holds and the invalidation refreshes. It never tallies `SupplierDetail.toys[].status`: that is each toy's overall status and disagrees as soon as two suppliers are flagged (FIN-004 with SUP-011 + SUP-032: tally 12/2, correct per-supplier 9/5). The SHOULD success toast reads the same entry after the invalidation resolves.
- **"View affected toys"** (panel, toast) links to `/f/$finisherId/toys?supplier={sid}`.
- **Flag POST body** is `{reason, flagged_by_finisher_id: fid}`.
- **409s.** Show the copy below, invalidate and close.
- **Toy detail.** When `affected_part_count === 0`, render the whole BOM expanded under "Bill of materials (N parts)" with each source's supplier and factory, and hide the "Why is this toy affected?" heading. Collapse clean lines only when at least one line is affected. (On a fresh start every toy is CLEAR, so the toy → part → supplier relation must be visible without a click.)
- **Most exposed toys** (SHOULD dashboard): D25.

**Copy overrides (replace the matching 03 §6 strings):**
- Preview totals are labelled "After flagging, {Finisher} would have…". Deltas use `Intl.NumberFormat('en-US', {signDisplay: 'exceptZero'})` and omit zeros ("+9 Confirmed, −2 Possible", never "+-2").
- The changed list is headed "{changed_toys.length} toys change status".
- Confirmed is explained as "contain a part whose every source would be flagged". The sentence "…a part that only {Supplier} supplies" is shown only when `before` has 0 Confirmed and 0 Possible.
- Empty states: `supplier.finisher_toy_count === 0` → "None of your toys use {Supplier}." Supplier used but `changed_toys` empty → "Your toys using {Supplier} are already Confirmed through other flags. No change."
- Flag 409: "{Supplier} is already flagged. Showing the latest status."
- Clear 409: "{Supplier} is no longer flagged. Showing the latest status."

### 6.3 Frontend tests

**Harness (MUST, replaces 03 §7 setup):**
- `router.tsx` exports `routeTree` and `createAppRouter({history, queryClient})` (router context carries the QueryClient); no module-level router singleton.
- `test/render.tsx`: `renderWithProviders(ui, {route = '/'})` builds a fresh `QueryClient({defaultOptions: {queries: {retry: false}}})` and `createRouter({routeTree: createRootRoute({component: () => ui}), history: createMemoryHistory({initialEntries: [route]})})`, wraps `RouterProvider` in `QueryClientProvider`, and awaits `router.load()`. Assertions use `await screen.findBy…`.
- `test/setup.ts`: MSW server lifecycle; stubs for `ResizeObserver`, `Element.prototype.hasPointerCapture`, `releasePointerCapture` and `scrollIntoView` (Radix Select/Dialog call them; jsdom lacks them). No `showModal` polyfill.

**Cases:**
- MUST **T11** (format, all money in cents): `fmtUSDCompact(160_331_886_390) === '$1.60B'`, `fmtUSD(2_156) === '$21.56'`, `fmtUSD(610) === '$6.10'`, `fmtUnits(1_906_062) === '1,906,062'`. Every `fmtUSD*` takes integer `*_cents`.
- MUST **T3** (TraceTree dual-source rows, TOY-0092 fixture from X8).
- SHOULD T1, T2, **T4** (expected POST body `{reason, flagged_by_finisher_id: 'FIN-004'}`), T8, T9, and the client.ts 502-empty-body → NETWORK test (§4.3).
- COULD the rest of 03 §7.

---

## 7. Build order and time budget (~3h; MUST = 2h45m + README)

| Time | Step | Tag | Demoable milestone |
|---|---|---|---|
| 0:00–0:20 | Repo skeleton (steps below) + root Makefile (`setup seed api web test`) | MUST | |
| 0:20–0:40 | Models (§3, UTCDateTime, settings paths) + `fairtoy seed` + auto-seed if empty + S1, S3, S4 | MUST | **M0:** DB seeded, counts correct |
| 0:40–1:00 | `domain/exposure.py` + engine unit tests 1–8 | MUST | |
| 1:00–1:40 | Endpoints 1–8 (services.py over the graph), exception handlers, X1–X8 + F1–F7 | MUST | **M1:** full assignment works in Swagger `/docs` (flag → toys → trace) |
| 1:40–1:55 | `gen:api`, client.ts, types.ts, format.ts, QueryState, StatusBadge, AppShell + FinisherSelect + header counts | MUST | |
| 1:55–2:15 | Toys list (TanStack Table, search schema) + toy detail TraceTree | MUST | **M2:** browse toys and traces in the browser |
| 2:15–2:35 | Suppliers list, supplier detail + flag panel, Flag + Clear dialogs, invalidation | MUST | **M3:** MUST demo script below works |
| 2:35–2:45 | Test harness + T11 + T3; smoke-run the demo script | MUST | **MUST complete** |
| 2:45–2:55 | README (decisions, run steps incl. "restart API after reseed", out of scope, "Planned, not built") | MUST (never dropped) | |
| 2:55–3:00 | Buffer | | |

**Web skeleton steps** (shadcn on Vite + Tailwind v4; TS 6 rejects `baseUrl`, so `paths` alone):
1. `npm create vite@latest web -- --template react-ts`, then `npm i tailwindcss @tailwindcss/vite @tanstack/react-query @tanstack/react-router @tanstack/react-table @tanstack/react-query-devtools zod lucide-react` and `npm i -D @types/node vitest @testing-library/react @testing-library/jest-dom jsdom msw openapi-typescript`.
2. `vite.config.ts`: `plugins: [react(), tailwindcss()]`, `resolve.alias: {'@': fileURLToPath(new URL('./src', import.meta.url))}`, and the D21 proxy `/api → http://localhost:8000`.
3. `"paths": {"@/*": ["./src/*"]}` (no `baseUrl`) in both `tsconfig.json` and `tsconfig.app.json`.
4. `src/index.css` starts with `@import "tailwindcss";`.
5. `npx shadcn@latest init -b radix`, then one `npx shadcn@latest add button card badge table input dialog select textarea label toggle-group collapsible tooltip skeleton alert separator sonner`.
6. Add the status tokens and the `@theme inline` mapping (§6.0).

**MUST demo script** (M3; no preview, no dashboard): FIN-004 Arbor & Finch → Suppliers, search "kalpa" → Kalpa Works (SUP-011) → Flag with a reason → panel shows Flagged, 19 Confirmed / 3 Possible, and "Your toys using this supplier" lists 22 → "View affected toys" (22 rows) → TOY-0220 Marble Rover trace (2 Confirmed lines, 1 Possible) → TOY-0092 Comet Fort (Possible, shared with FIN-001) → back to Kalpa Works → Clear with a note → header counts return to all Clear. 03 §1's preview step is SHOULD.

**SHOULD, only if ahead of schedule** (priority order; whatever is not built is listed in the README under "Planned, not built"): flag preview (endpoint 9 + dialog block + X17), dashboard page (D25), history list, sonner toasts, per-source unit cost, `data_issue` + endpoint 10 + DQ page (S2), X9–X16, frontend T1/T2/T4/T8/T9 + client 502 test, OpenAPI snapshot test, 422-on-malformed-id, `/health`.

**Cut or demoted vs 01–03:** server paging/sort/search (D8); `/exposure/toys` recall list (D10, now COULD as CSV); flat `trace` payload (D9); separate history endpoint (D12); flag preview MUST→SHOULD (D11); dashboard MUST→SHOULD (the shell header carries the status counts); idempotent `changed` + embedded summary on flag (D3); `ingestion_run`, hash-skip, per-row reject pipeline, orphan-flag check (D16, now COULD); factory-scoped flags and the `factory_id` column (D14); flagged-part-cost metric (D7, dropped); repositories layer (D17); "All finishers" view and `status_counts` on finishers (D4, D24, now COULD); multi-supplier what-if, `/flags` audit log, CSV export, SQL cross-check (COULD).

---

## 8. Deliberately out of scope / next steps (README)

**Out of scope, on purpose:** auth, accounts and tenancy (finisher is a view scope, not a security boundary); CRUD for suppliers/parts/toys/BOM (CSV seed is the input channel; 03 §8, 02 §9); retailers and orders (no data); tier-2 materials; optimistic updates; mobile layout and i18n; Alembic, Postgres, Docker; materialised exposure; any cost, margin or recall-cost figure (unit costs are inconsistent with prices; D7).

**Next steps:**
1. **Lot-level allocation / source pinning:** record which part_source went into a batch (or let a finisher pin its actual source). That turns POSSIBLE into CONFIRMED or CLEAR, and it is the real fix for the 22 dual-sourced parts.
2. Factory-scoped flags (nullable `factory_id` on the flag; the engine change is about 5 lines; 01 T17 expects 21/34/250 for FAC-0147).
3. Multi-supplier what-if sandbox (the preview with sets), CSV export of the trace for retailers, platform-wide "All finishers" view.
4. Recall workflow per toy (`recall_planned → recalled`), and retailer and order data to model the halt itself.
5. Data import API with a dry-run reject report (01 §3.2 codes), hash-based idempotency, `ingestion_run` audit.
6. Server paging, sorting and search once catalogues exceed a few hundred rows; Postgres and the SQL exposure path (01 §4.4) at millions of BOM lines.
7. Auth plus tenant boundary; flag attribution to users; second-approver for flags; webhooks on flag changes.
8. Reconcile unit-cost data with its owner before any cost metric.
