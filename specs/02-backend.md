# FairToy — Backend spec (Python API)

Status: draft for reconciliation. Reads with `00-context.md`. Model names follow the baseline in the brief; where this spec depends on a choice the **data spec (01)** owns, it says so in a `DEPENDS ON 01` callout.

Priority tags: **[M]** MUST (core, ~3h budget), **[S]** SHOULD (do it if MUSTs are green), **[C]** COULD (stretch, can be left out). Backend share of the 3h budget: about **75 minutes for MUST**, plus about 25 minutes for SHOULD.

---

## 0. Baseline and assumptions

| Item | Choice | Why |
|---|---|---|
| Runtime | Python 3.12, `uv` | Given. |
| Web | FastAPI + Pydantic v2 | Given. Its OpenAPI output is the contract with the frontend (§6). |
| DB | SQLite file via SQLAlchemy 2.0 (sync `Session`, typed `Mapped[]`) | The data is 10k BOM lines and there is one user. Async adds nothing here. |
| Config | `pydantic-settings` (one extra dep) | Env-var config with typed defaults in about 10 lines. |
| CLI | stdlib `argparse` via a `[project.scripts]` entry | No Typer/Click dependency is needed for 2 commands. |
| Tests | `pytest`, `fastapi.testclient.TestClient`, `httpx` | Given. |
| Lint | `ruff` (dev dep) [C] | Cheap hygiene. |

**Assumed data-layer model** (owned by 01; the API depends on the shape, not on the column names):

| Model | Key | Notes the API relies on |
|---|---|---|
| `Finisher` | `finisher_id` (str, `FIN-001`) | 8 rows. |
| `Supplier` | `supplier_id` (str) | 50 rows. SUP-038 has no factories or parts, so it must still list and flag cleanly. |
| `Factory` | `factory_id` (str), FK `supplier_id` | `address_line` and `city` are nullable (6 rows are blank). |
| `Part` | `part_id` (str) | The part *spec*: `part_name` only. 400 rows. |
| `PartSource` | surrogate `id`; unique (`part_id`,`supplier_id`,`factory_id`) | `unit_cost_usd`. 422 rows. 22 parts have 2 sources. |
| `Toy` | surrogate `id: int`; unique (`toy_id`,`finisher_id`) | 305 rows. `toy_id` repeats across finishers (TOY-0028/0036/0092/0108/0270). |
| `BomLine` | (`toy_id` code, `part_id`), `quantity` | **DEPENDS ON 01:** the BOM keys on the toy *code*, so both TOY-0036 rows share one BOM. If 01 duplicates BOM lines per surrogate toy instead, the engine below works unchanged; only the repository join changes. |
| `SupplierFlag` | `id: int` | `supplier_id`, `status` (`active` / `cleared`), `reason`, `flagged_at`, `cleared_at`, `clear_note`. **At most one `active` row per supplier**, enforced by a partial unique index `WHERE status='active'`. History = every row for the supplier. |
| `IngestionIssue` [S] | `id` | `severity`, `code`, `entity`, `entity_id`, `message`. Written by the seed (owned by 01) and read by `/meta/data-quality`. |

**Exposure statuses** (definition owned by 01; implemented here in `domain/exposure.py`):
- `CONFIRMED`: the toy's BOM contains a part where **every** source is a flagged supplier.
- `POSSIBLE`: not CONFIRMED, but some part has a flagged source **and** an unflagged alternative. We cannot know which source went into the toy.
- `CLEAR`: no BOM part has a flagged source.

**Product decision: flags are platform-wide, not per finisher.** Child labour at a supplier is a fact about that supplier, and sharing it is the platform's network value. Per-tenant flags would need auth, which is out of scope. A flag can carry an optional `flagged_by_finisher_id` for attribution. Exposure is still *reported* per finisher through `finisher_id` scoping. Reconciler: if 01 or 03 chose per-finisher flags, the flag endpoints move under `/finishers/{id}/…`. The engine is unaffected, because it only takes a set of flagged supplier ids.

---

## 1. Project layout and layering [M]

```
fairtoy/
├── Makefile                      # root: setup, seed, api, test, openapi, dev (api+web)
├── data/raw/*.csv
└── backend/
    ├── pyproject.toml            # uv-managed; [project.scripts] fairtoy = "fairtoy.cli:main"
    ├── var/                      # gitignored; fairtoy.db lives here
    ├── openapi.json              # committed snapshot (make openapi) — frontend generates types from it
    ├── src/fairtoy/
    │   ├── config.py             # Settings (pydantic-settings)
    │   ├── db.py                 # engine, SessionLocal, get_session dependency, PRAGMA foreign_keys=ON
    │   ├── models.py             # ORM (01 owns the schema)
    │   ├── ingest/               # 01 owns: load.py (CSV → DB), quality.py (IngestionIssue)
    │   ├── cli.py                # `fairtoy db reset|seed` (argparse)
    │   ├── domain/
    │   │   └── exposure.py       # PURE engine: Graph + flagged set → per-toy result. No SQLAlchemy import.
    │   ├── repositories/
    │   │   ├── graph_repo.py     # loads the static supply graph (toys, BOM, sources) into domain types
    │   │   ├── flag_repo.py      # active flags, history, insert/clear
    │   │   └── catalog_repo.py   # finishers, suppliers, factories, parts (read queries)
    │   ├── services/
    │   │   ├── exposure_service.py  # graph cache + flags → engine → scoped/sorted/paged views, summary, preview
    │   │   ├── flag_service.py      # idempotent flag/clear, validation, transaction
    │   │   └── catalog_service.py   # supplier list/detail aggregates, toy detail BOM tree
    │   └── api/
    │       ├── app.py            # create_app(settings): routers, CORS, error handlers, operation ids
    │       ├── deps.py           # get_session, get_finisher_scope (validates finisher_id), Pagination
    │       ├── errors.py         # ApiError(code, status, message), handlers
    │       ├── schemas/          # Pydantic I/O models: common.py, toys.py, suppliers.py, flags.py, exposure.py, meta.py
    │       └── routers/          # finishers.py, toys.py, suppliers.py, flags.py, exposure.py, meta.py
    └── tests/
        ├── conftest.py           # seeded temp DB (session scope), client, flag reset per test
        ├── unit/test_exposure_engine.py
        ├── unit/test_flag_service.py
        └── api/test_*.py
```

**Layering rules:**
- Routers handle HTTP only: parse params, call one service method, return a schema. They never use the ORM.
- Services own the transactions (`with session.begin()`) and the business rules (idempotency, scoping).
- Repositories are the only code that touches SQLAlchemy queries.
- `domain/exposure.py` is pure Python over frozen dataclasses. This is what makes the what-if preview and the unit tests trivial.

**Config** (`FAIRTOY_` env prefix):

| Setting | Default | Notes |
|---|---|---|
| `FAIRTOY_DATABASE_URL` | `sqlite:///./var/fairtoy.db` | Tests override this with a tmp path. |
| `FAIRTOY_RAW_DATA_DIR` | `../data/raw` | Used by the seed. |
| `FAIRTOY_CORS_ORIGINS` | `["http://localhost:5173"]` | Vite dev server. |
| `FAIRTOY_API_PREFIX` | `/api` | |

**DB creation and seed:**
```bash
uv run fairtoy db reset            # drop_all + create_all + seed from CSVs + write IngestionIssues (idempotent, ~1s)
uv run fairtoy db seed --flags demo  # [C] additionally flag SUP-011 with a demo reason, so the UI isn't empty on first load
```
`create_all` is used, with no Alembic (see §9). `reset` wipes flags. It is a dev tool.

**Makefile targets:**
```make
setup:   cd backend && uv sync
seed:    cd backend && uv run fairtoy db reset
api:     cd backend && uv run uvicorn fairtoy.api.app:app --reload --port 8000
test:    cd backend && uv run pytest -q
openapi: cd backend && uv run python -c "import json; from fairtoy.api.app import app; print(json.dumps(app.openapi(), indent=2))" > openapi.json
```
`app.py` exposes the module-level `app = create_app(Settings())`. Tests call `create_app(test_settings)`. On startup, if the DB file is missing, the app logs `run "make seed"` and fails fast. It does not auto-seed silently.

---

## 2. API conventions [M]

- Base path is `/api`. All JSON uses snake_case (the frontend keeps snake_case in its generated types, with no casing transform).
- **Ids:** business codes (`SUP-011`, `PRT-0028`, `FIN-003`, `FAC-0051`) are used as path params. **Toys use the integer surrogate `id`** in paths (`/api/toys/{id}`), because `toy_id` is not unique. Every toy payload carries `id`, `toy_id` and `finisher_id`. The seed inserts toys in CSV order, so ids are deterministic across reseeds.
- **Finisher scoping:** `finisher_id` is an optional query param on toys, suppliers and exposure endpoints. When it is absent, the response is platform-wide (the demo/admin view). An unknown finisher returns `404 FINISHER_NOT_FOUND`. The UI always sends it once a finisher is picked.
- **Pagination:** `limit` (default 50, max 500) and `offset` (default 0). Paged responses use the envelope `Page[T] = {items: T[], total: int, limit: int, offset: int}`. 305 toys fit in one page of 500. The frontend may page client-side, but the server supports paging so the contract doesn't change later.
- **Sort:** `sort=<field>` for ascending and `sort=-<field>` for descending. The allowed fields are listed per endpoint as an `enum` in OpenAPI. Ties break by `toy_id`/`supplier_id`, then `finisher_id`, so the order is stable.
- **Search:** `q` is a case-insensitive substring match on code or name.
- **Multi-value filters** repeat the key: `status=CONFIRMED&status=POSSIBLE`.
- **Money:** USD as JSON numbers rounded to 2 dp (floats). These values are for display only and the frontend does no money arithmetic. Units are ints.
- **Timestamps:** ISO-8601 UTC strings (`2026-10-26T14:30:00Z`).
- **Error format (every non-2xx response):**
```json
{ "error": { "code": "SUPPLIER_NOT_FOUND", "message": "Supplier 'SUP-999' does not exist.", "details": null } }
```
`RequestValidationError` is re-shaped to `422 {"error": {"code": "VALIDATION_ERROR", "message": "...", "details": [{"loc": ["query","limit"], "msg": "...", "type": "..."}]}}`. Unhandled exceptions return `500 INTERNAL_ERROR` with no stack trace (the stack trace is logged).

| HTTP | code | When |
|---|---|---|
| 404 | `FINISHER_NOT_FOUND`, `SUPPLIER_NOT_FOUND`, `TOY_NOT_FOUND` | Unknown id. |
| 409 | `SUPPLIER_NOT_FLAGGED` | Clearing a supplier that has never been flagged. |
| 422 | `VALIDATION_ERROR` | Bad params or body (e.g. an empty reason, `limit>500`, a bad `status`). |

### Shared schemas (`schemas/common.py`)
```python
ExposureStatus = Literal["CONFIRMED", "POSSIBLE", "CLEAR"]

class Page[T](BaseModel):           # PEP 695 generic; FastAPI 0.115+ renders it as Page_ToyListItem_
    items: list[T]; total: int; limit: int; offset: int

class Impact(BaseModel):
    units_per_year: int
    revenue_usd: float              # retail_price_usd * units_per_year

class SupplierRef(BaseModel):  supplier_id: str; supplier_name: str
class FactoryRef(BaseModel):   factory_id: str; factory_name: str; city: str | None; country: str
class PartRef(BaseModel):      part_id: str; part_name: str
class ToyRef(BaseModel):       id: int; toy_id: str; toy_name: str; finisher_id: str
```

---

## 3. Endpoints

### 3.0 Index

| # | Tag | Method | Path | Purpose |
|---|---|---|---|---|
| 1 | M | GET | `/api/health` | Liveness check plus DB row counts. |
| 2 | M | GET | `/api/finishers` | Finisher picker. |
| 3 | M | GET | `/api/toys` | Toy list with status and impact. |
| 4 | M | GET | `/api/toys/{id}` | Toy detail: BOM tree and exposure trace. |
| 5 | M | GET | `/api/suppliers` | Supplier list with flag state, # parts, # toys. |
| 6 | M | GET | `/api/suppliers/{supplier_id}` | Supplier detail: factories, parts, toys touched, active flag. |
| 7 | M | POST | `/api/suppliers/{supplier_id}/flag` | Flag (idempotent). |
| 8 | S | POST | `/api/suppliers/{supplier_id}/flag/clear` | Clear the flag with a note (idempotent). |
| 9 | S | GET | `/api/suppliers/{supplier_id}/flags` | Flag history for one supplier. |
| 10 | M | GET | `/api/exposure/summary` | Counts by status, units and revenue at risk. |
| 11 | M | GET | `/api/exposure/toys` | Affected toys with trace paths (the "recall list"). |
| 12 | S | GET | `/api/exposure/preview` | What-if: impact of flagging or clearing suppliers before committing. |
| 13 | S | GET | `/api/meta/data-quality` | Ingestion report. |
| 14 | C | GET | `/api/exposure/toys.csv` | CSV export of affected toys. |
| 15 | C | GET | `/api/flags` | Platform-wide flag audit log. |

Clear is SHOULD rather than MUST: the assignment's minimum is flag plus trace. In practice it is about 15 minutes of work and makes the demo repeatable, so it should land.

### 3.1 `GET /api/health` [M]
`200 {"status": "ok", "counts": {"finishers": 8, "suppliers": 50, "factories": 231, "parts": 400, "part_sources": 422, "toys": 305, "bom_lines": 10463}, "active_flags": 1}`

### 3.2 `GET /api/finishers` [M]
No params (8 rows) and not paged.
```python
class FinisherOut(BaseModel):
    finisher_id: str; finisher_name: str; hq_country: str
    toy_count: int
    status_counts: dict[ExposureStatus, int]   # current exposure, so the picker can show a red dot
```
```json
[{"finisher_id":"FIN-003","finisher_name":"Moonpath Brands","hq_country":"Denmark","toy_count":37,
  "status_counts":{"CONFIRMED":24,"POSSIBLE":4,"CLEAR":9}}]
```
(All example numbers assume **SUP-011 Kalpa Works is the only active flag**. They were computed from the raw CSVs.)

### 3.3 `GET /api/toys` [M]

| Param | Type | Default | Notes |
|---|---|---|---|
| `finisher_id` | str? | — | Scope. |
| `q` | str? | — | Matches `toy_id` / `toy_name`. |
| `status` | ExposureStatus[]? | all | Repeatable. |
| `sort` | enum | `-revenue_at_risk`… see note | `toy_name`, `toy_id`, `units_per_year`, `annual_revenue_usd`, `status` (CONFIRMED > POSSIBLE > CLEAR), each with an optional `-` prefix. Default is `status,-annual_revenue_usd`, which puts the worst and biggest toys first. |
| `limit`, `offset` | int | 50, 0 | |

```python
class ToyListItem(ToyRef):
    retail_price_usd: float
    units_per_year: int
    annual_revenue_usd: float
    part_count: int                      # distinct BOM parts
    status: ExposureStatus
    flagged_supplier_ids: list[str]      # suppliers driving the status (empty if CLEAR)
    bom_shared_with: list[ToyRef]        # other toy rows sharing this toy_id's BOM (TOY-0036 → FIN-004 row)
```
`200 Page[ToyListItem]`; `404` for an unknown finisher.
```json
{"items":[
  {"id":178,"toy_id":"TOY-0093","toy_name":"Coral Rover","finisher_id":"FIN-003",
   "retail_price_usd":79.3,"units_per_year":3973041,"annual_revenue_usd":315062151.3,"part_count":23,
   "status":"POSSIBLE","flagged_supplier_ids":["SUP-011"],"bom_shared_with":[]}],
 "total":37,"limit":50,"offset":0}
```
(`id` is the 1-based CSV row order: TOY-0093/FIN-003 is row 178, TOY-0122/FIN-003 is row 90. `part_count` is real.)

### 3.4 `GET /api/toys/{id}` [M]
This is the full toy view: the BOM as a **nested tree** (part → sources), plus the exposure **trace as a flat list of paths**.

```python
class SourceOut(BaseModel):
    supplier: SupplierRef
    factory: FactoryRef
    unit_cost_usd: float
    flagged: bool                     # supplier has an active flag
    flag_id: int | None

class BomPartOut(BaseModel):
    part: PartRef
    quantity: int
    sourcing: Literal["SINGLE", "DUAL"]  # len(sources) == 1 vs > 1 (len > 2 also counts as DUAL)
    status: ExposureStatus               # part-level: all sources flagged / some / none
    sources: list[SourceOut]

class TracePath(BaseModel):            # one row per (BOM part × flagged source)
    status: Literal["CONFIRMED", "POSSIBLE"]
    part: PartRef
    quantity: int
    supplier: SupplierRef
    factory: FactoryRef
    flag_id: int
    flag_reason: str
    flagged_at: datetime
    alternatives: list[SourceOut]      # unflagged sources of the same part (non-empty iff POSSIBLE)

class ToyDetail(ToyListItem):
    bom: list[BomPartOut]              # sorted: CONFIRMED parts, POSSIBLE, then by part_id
    trace: list[TracePath]             # sorted: CONFIRMED first, then part_id
    impact_at_risk: Impact | None      # = toy's full units & revenue if status != CLEAR (business rule: whole toy halts)
```
`200 ToyDetail`; `404 TOY_NOT_FOUND`.

```json
{"id":90,"toy_id":"TOY-0122","toy_name":"Cobalt Cottage","finisher_id":"FIN-003",
 "retail_price_usd":73.58,"units_per_year":327073,"annual_revenue_usd":24066031.34,"part_count":49,
 "status":"CONFIRMED","flagged_supplier_ids":["SUP-011"],"bom_shared_with":[],
 "impact_at_risk":{"units_per_year":327073,"revenue_usd":24066031.34},
 "trace":[
  {"status":"CONFIRMED","part":{"part_id":"PRT-0060","part_name":"soft filling"},"quantity":3,
   "supplier":{"supplier_id":"SUP-011","supplier_name":"Kalpa Works"},
   "factory":{"factory_id":"FAC-0049","factory_name":"Kalpa Works — Penang Plant","city":"Penang","country":"Malaysia"},
   "flag_id":1,"flag_reason":"Audit report 2026-10: under-age workers on line 3","flagged_at":"2026-10-26T14:30:00Z",
   "alternatives":[]},
  {"status":"POSSIBLE","part":{"part_id":"PRT-0028","part_name":"LED array"},"quantity":1,
   "supplier":{"supplier_id":"SUP-011","supplier_name":"Kalpa Works"},
   "factory":{"factory_id":"FAC-0051","factory_name":"Kalpa Works — Ningbo Plant","city":"Ningbo","country":"China"},
   "flag_id":1,"flag_reason":"Audit report 2026-10: under-age workers on line 3","flagged_at":"2026-10-26T14:30:00Z",
   "alternatives":[{"supplier":{"supplier_id":"SUP-040","supplier_name":"Anhui Manufacturing"},
     "factory":{"factory_id":"FAC-0185","factory_name":"Anhui Manufacturing — Dongguan Plant","city":"Dongguan","country":"China"},
     "unit_cost_usd":7.41,"flagged":false,"flag_id":null}]}],
 "bom":[{"part":{"part_id":"PRT-0060","part_name":"soft filling"},"quantity":3,"sourcing":"SINGLE","status":"CONFIRMED",
   "sources":[{"supplier":{"supplier_id":"SUP-011","supplier_name":"Kalpa Works"},"factory":{"factory_id":"FAC-0049","factory_name":"Kalpa Works — Penang Plant","city":"Penang","country":"Malaysia"},"unit_cost_usd":3.66,"flagged":true,"flag_id":1}]},
   "… 48 more parts"]}
```

**Trace representation: a flat list of paths, not a nested tree.** Reasons:
1. Each path *is* one toy → part → factory → supplier chain. The UI renders it as one breadcrumb row or table row with no recursion. This is the trace the assignment literally asks for.
2. A toy can be hit by several parts and several flagged suppliers (TOY-0052 Comet Digger has 3 paths: PRT-0375 CONFIRMED, plus PRT-0269 and PRT-0028 POSSIBLE). A list sorts, filters ("only CONFIRMED") and exports to CSV directly. A tree needs flattening for all of those.
3. The tree view already exists as `bom` (part → sources) for the browsing use case. Grouping paths by supplier for a tree UI is a one-line `groupBy` client-side.
4. `alternatives` sits inline on each path, so the UI can explain *why* a path is POSSIBLE ("also sourced from SUP-040, not flagged") without a second lookup.

### 3.5 `GET /api/suppliers` [M]

| Param | Type | Notes |
|---|---|---|
| `finisher_id` | str? | Scopes `toy_count` and `toys_at_risk`. Suppliers themselves are global. |
| `q` | str? | `supplier_id` / `supplier_name`. |
| `flagged` | bool? | `true`, `false`, or omitted for all. |
| `sort` | enum | `supplier_name` (default), `supplier_id`, `part_count`, `toy_count`, `flagged_at`, each with an optional `-` prefix. |
| `limit`, `offset` | | 50 rows means a single page at default limits. |

```python
class SupplierListItem(SupplierRef):
    hq_country: str
    factory_count: int
    part_count: int                  # distinct part_ids sourced from this supplier
    sole_source_part_count: int      # of those, parts with no other supplier (flagging these → CONFIRMED)
    toy_count: int                   # distinct toy rows (in scope) whose BOM uses any of its parts
    is_flagged: bool
    active_flag: FlagOut | None
```
```json
{"items":[{"supplier_id":"SUP-011","supplier_name":"Kalpa Works","hq_country":"China","factory_count":6,
  "part_count":10,"sole_source_part_count":8,"toy_count":28,"is_flagged":true,
  "active_flag":{"id":1,"supplier_id":"SUP-011","status":"active","reason":"Audit report 2026-10: under-age workers on line 3",
   "flagged_by_finisher_id":"FIN-003","flagged_at":"2026-10-26T14:30:00Z","cleared_at":null,"clear_note":null}}],
 "total":50,"limit":50,"offset":0}
```
(`toy_count` here is for `finisher_id=FIN-003`: 28 of its 37 toys. Platform-wide, SUP-011 touches 179 of 305 toy rows.)

**Note for the UI:** flagging one supplier touches more than half the catalogue (SUP-011 touches 179 of 305 toy rows; SUP-040 alone would make 174 CONFIRMED and 28 POSSIBLE). That is why the toy lists default-sort by status and revenue, and why `/exposure/preview` matters.

### 3.6 `GET /api/suppliers/{supplier_id}` [M]
Query: `finisher_id?` (scopes `toys`).
```python
class FactoryOut(FactoryRef):
    address_line: str | None
    part_count: int

class SupplierPartOut(BaseModel):
    part: PartRef
    factory_id: str
    unit_cost_usd: float
    sourcing: Literal["SINGLE", "DUAL"]
    other_sources: list[SourceOut]   # alternatives from other suppliers

class SupplierToyOut(ToyRef):
    via_part_ids: list[str]
    status_if_flagged: Literal["CONFIRMED", "POSSIBLE"]   # given current flags + this supplier flagged
    current_status: ExposureStatus
    annual_revenue_usd: float

class SupplierDetail(SupplierListItem):
    factories: list[FactoryOut]
    parts: list[SupplierPartOut]
    toys: list[SupplierToyOut]       # not paged: at most 305 rows
    flag_history: list[FlagOut]      # newest first (same data as endpoint 9)
```
`200`; `404 SUPPLIER_NOT_FOUND`. SUP-038 Sunrise Group returns empty `factories`, `parts` and `toys`. It is still flaggable.

`status_if_flagged` costs one engine run with `flagged ∪ {supplier}`. It lets the supplier page say "flagging this would CONFIRM 24 toys" even when no preview call is made.

### 3.7 Flags [M/S]

```python
class FlagCreate(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)]
    flagged_by_finisher_id: str | None = None      # validated if present → 404 FINISHER_NOT_FOUND

class FlagClear(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)]

class FlagOut(BaseModel):
    id: int; supplier_id: str
    status: Literal["active", "cleared"]
    reason: str; flagged_by_finisher_id: str | None; flagged_at: datetime
    cleared_at: datetime | None; clear_note: str | None

class FlagResult(BaseModel):
    flag: FlagOut
    changed: bool                         # false = idempotent no-op
    summary: ExposureSummary              # platform-wide after the change (scoped if ?finisher_id=)
```

| Endpoint | Request | Responses | Semantics |
|---|---|---|---|
| `POST /suppliers/{sid}/flag` [M] | `FlagCreate` (+ `?finisher_id` to scope the returned summary) | `201` new flag, `changed=true` · `200` already active: returns the **existing** flag, `changed=false`, and the reason is **not** overwritten · `404` · `422` | Idempotent create. |
| `POST /suppliers/{sid}/flag/clear` [S] | `FlagClear` | `200 changed=true`, active flag cleared · `200 changed=false`, already cleared: returns the most recent cleared flag · `409 SUPPLIER_NOT_FLAGGED` if never flagged · `404` | Idempotent clear. |
| `GET /suppliers/{sid}/flags` [S] | — | `200 list[FlagOut]`, newest first | History. Re-flagging after a clear creates a **new row**; rows are never mutated except for `active→cleared`. |
| `GET /flags` [C] | `status?`, `limit`, `offset` | `200 Page[FlagOut]` | Audit log. |

Why POST `/flag` plus POST `/flag/clear` rather than `PUT/DELETE /flag`: a clear carries a required body (note), DELETE bodies are poorly supported, and the history must not be deleted. Returning the post-change `summary` saves the UI a refetch round-trip; the UI still invalidates its toy queries.

Example `POST /api/suppliers/SUP-011/flag?finisher_id=FIN-003` → `201`:
```json
{"flag":{"id":1,"supplier_id":"SUP-011","status":"active","reason":"Audit report 2026-10: under-age workers on line 3",
  "flagged_by_finisher_id":"FIN-003","flagged_at":"2026-10-26T14:30:00Z","cleared_at":null,"clear_note":null},
 "changed":true,
 "summary":{"finisher_id":"FIN-003","flagged_supplier_count":1,"toy_count":37,
  "by_status":{"CONFIRMED":{"toys":24,"units_per_year":33855167,"revenue_usd":1433712232.69},
               "POSSIBLE":{"toys":4,"units_per_year":10502223,"revenue_usd":804877099.06},
               "CLEAR":{"toys":9,"units_per_year":15678971,"revenue_usd":954380659.66}}}}
```

### 3.8 `GET /api/exposure/summary` [M]
Query: `finisher_id?`.
```python
class StatusBucket(BaseModel):
    toys: int; units_per_year: int; revenue_usd: float

class ExposureSummary(BaseModel):
    finisher_id: str | None
    flagged_supplier_count: int
    toy_count: int
    by_status: dict[ExposureStatus, StatusBucket]    # always all 3 keys
    by_finisher: list[FinisherBucket] | None = None  # [C] only when finisher_id is absent
```
CONFIRMED and POSSIBLE are reported **separately and never summed** into one "at risk" figure. The UI decides how to present "worst case" (C+P) against "certain" (C). Platform-wide, with SUP-011 flagged: CONFIRMED 158 toys / $13.87bn, POSSIBLE 21 / $2.21bn, CLEAR 126.

### 3.9 `GET /api/exposure/toys` [M]
This is the "recall list": toys whose status is not CLEAR, each with its trace.

| Param | Notes |
|---|---|
| `finisher_id?`, `q?`, `limit`, `offset` | As in §2. |
| `status` | Repeatable: `CONFIRMED`, `POSSIBLE`. Default is both. `CLEAR` → 422. |
| `supplier_id` | Repeatable. Only toys reached by these flagged suppliers ("what did SUP-011 do to me"). |
| `sort` | Same as `/toys`. |

```python
class AffectedToy(ToyListItem):
    trace: list[TracePath]
```
`200 Page[AffectedToy]`. Example item:
```json
{"id":178,"toy_id":"TOY-0093","toy_name":"Coral Rover","finisher_id":"FIN-003","retail_price_usd":79.3,
 "units_per_year":3973041,"annual_revenue_usd":315062151.3,"part_count":23,"status":"POSSIBLE",
 "flagged_supplier_ids":["SUP-011"],"bom_shared_with":[],
 "trace":[{"status":"POSSIBLE","part":{"part_id":"PRT-0028","part_name":"LED array"},"quantity":7,
   "supplier":{"supplier_id":"SUP-011","supplier_name":"Kalpa Works"},
   "factory":{"factory_id":"FAC-0051","factory_name":"Kalpa Works — Ningbo Plant","city":"Ningbo","country":"China"},
   "flag_id":1,"flag_reason":"Audit report 2026-10: under-age workers on line 3","flagged_at":"2026-10-26T14:30:00Z",
   "alternatives":[{"supplier":{"supplier_id":"SUP-040","supplier_name":"Anhui Manufacturing"},
     "factory":{"factory_id":"FAC-0185","factory_name":"Anhui Manufacturing — Dongguan Plant","city":"Dongguan","country":"China"},
     "unit_cost_usd":7.41,"flagged":false,"flag_id":null}]}]}
```
(Payload: about 180 toys × about 2 paths × about 0.6 KB is about 200 KB at worst unpaged. That is fine.)

### 3.10 `GET /api/exposure/preview` [S] (what-if)
Query: `flag=SUP-040` (repeatable), `clear=SUP-011` (repeatable), `finisher_id?`. Unknown supplier → 404. Nothing is written.
```python
class StatusChange(BaseModel):
    toy: ToyRef; from_status: ExposureStatus; to_status: ExposureStatus; annual_revenue_usd: float

class ExposurePreview(BaseModel):
    current: ExposureSummary
    projected: ExposureSummary
    changed_toys: list[StatusChange]      # only toys whose status changes, sorted by severity then revenue
```
Example: with SUP-011 active, `?flag=SUP-040&finisher_id=FIN-003` → projected CONFIRMED 33, POSSIBLE 2, CLEAR 2 (from 24/4/9). TOY-0093 moves POSSIBLE → CONFIRMED because both sources of PRT-0028 are now flagged.

GET is correct here because the call is safe and cacheable. The UI calls it when the "Flag supplier" dialog opens, so the confirm button can read "Flag (adds 9 CONFIRMED toys, $X at risk)".

### 3.11 `GET /api/meta/data-quality` [S]
**DEPENDS ON 01** for which checks exist. The API just serves `IngestionIssue` rows plus counts.
```python
class DataQualityIssue(BaseModel):
    severity: Literal["info", "warning", "error"]
    code: str            # e.g. DUPLICATE_PART_ID_DUAL_SOURCED, DUPLICATE_TOY_ID_ACROSS_FINISHERS,
                         #      SUPPLIER_WITHOUT_PARTS, FACTORY_MISSING_ADDRESS, DUPLICATE_FACTORY_NAME
    entity: str          # "part" | "toy" | "supplier" | "factory" | "bom_line"
    entity_id: str
    message: str

class DataQualityReport(BaseModel):
    loaded_at: datetime
    source_files: dict[str, int]           # file → rows read
    loaded: dict[str, int]                 # table → rows written
    issue_counts: dict[str, int]           # code → n
    issues: list[DataQualityIssue]
```
```json
{"loaded_at":"2026-10-26T14:08:00Z",
 "source_files":{"parts.csv":422,"toys.csv":305,"bill_of_materials.csv":10463,"factories.csv":231,"suppliers.csv":50,"finishers.csv":8},
 "loaded":{"part":400,"part_source":422,"toy":305,"bom_line":10463},
 "issue_counts":{"DUPLICATE_PART_ID_DUAL_SOURCED":22,"DUPLICATE_TOY_ID_ACROSS_FINISHERS":5,"SUPPLIER_WITHOUT_PARTS":1,"FACTORY_MISSING_ADDRESS":6},
 "issues":[{"severity":"info","code":"DUPLICATE_PART_ID_DUAL_SOURCED","entity":"part","entity_id":"PRT-0028",
   "message":"2 sources: SUP-011/FAC-0051 $6.10, SUP-040/FAC-0185 $7.41. BOM cannot tell which was used → POSSIBLE exposure."}]}
```

### 3.12 `GET /api/exposure/toys.csv` [C]
This takes the same params as §3.9 and returns `text/csv` with `Content-Disposition: attachment; filename="fairtoy-affected-FIN-003-2026-10-26.csv"`. It has **one row per trace path** (the flat trace makes this free):
`finisher_id,toy_id,toy_name,status,part_id,part_name,quantity,supplier_id,supplier_name,factory_id,factory_name,factory_country,alternatives,units_per_year,annual_revenue_usd`. It uses the stdlib `csv` module with a `StreamingResponse`.

---

## 4. Exposure engine and service design [M]

### 4.1 Domain types (`domain/exposure.py`)
```python
@dataclass(frozen=True, slots=True)
class Source:  part_id: str; supplier_id: str; factory_id: str; unit_cost_usd: float

@dataclass(frozen=True, slots=True)
class ToyRow:  id: int; toy_id: str; finisher_id: str; retail_price_usd: float; units_per_year: int

@dataclass(frozen=True)
class Graph:                                      # static after seed
    toys: dict[int, ToyRow]
    bom: dict[str, tuple[tuple[str, int], ...]]   # toy_id code → ((part_id, qty), ...)
    sources: dict[str, tuple[Source, ...]]        # part_id → sources

@dataclass(frozen=True, slots=True)
class Hit:     part_id: str; quantity: int; source: Source; status: Literal["CONFIRMED","POSSIBLE"]
               # alternatives = graph.sources[part_id] minus flagged

@dataclass(frozen=True, slots=True)
class ToyExposure: toy_id_pk: int; status: ExposureStatus; hits: tuple[Hit, ...]

def compute_exposure(graph: Graph, flagged: frozenset[str]) -> dict[int, ToyExposure]: ...
```

### 4.2 Algorithm (pure Python, compute on read)
```python
def compute_exposure(graph, flagged):
    # 1. part-level: once per part, not per BOM line  — O(|PartSource|) = 422
    part_hits: dict[str, tuple[str, list[Source]]] = {}
    for part_id, srcs in graph.sources.items():
        bad = [s for s in srcs if s.supplier_id in flagged]
        if bad:
            part_hits[part_id] = ("CONFIRMED" if len(bad) == len(srcs) else "POSSIBLE", bad)
    # 2. BOM-level: per distinct toy code — O(|BomLine|) = 10,463
    by_code: dict[str, tuple[ExposureStatus, tuple[Hit, ...]]] = {}
    for code, lines in graph.bom.items():
        hits = tuple(Hit(p, q, s, st) for p, q in lines if p in part_hits
                     for st, bad in [part_hits[p]] for s in bad)
        status = ("CONFIRMED" if any(h.status == "CONFIRMED" for h in hits)
                  else "POSSIBLE" if hits else "CLEAR")
        by_code[code] = (status, hits)
    # 3. fan out to toy rows (TOY-0036 FIN-008 and FIN-004 share one result) — O(|Toy|) = 305
    return {t.id: ToyExposure(t.id, *by_code[t.toy_id]) for t in graph.toys.values()}
```
- **Complexity:** O(sources + BOM lines + toys), about 11k dict ops, **under 10 ms** in CPython. A preview runs it twice. Supplier detail runs it twice (current, and current ∪ {sid}).
- **Status rule edge cases** (to be pinned in tests): a part with 2 sources from the *same* supplier (it does not occur in the data, but the rule handles it) is CONFIRMED when that supplier is flagged. When both suppliers of a dual-sourced part are flagged, it is CONFIRMED. A toy with one CONFIRMED and several POSSIBLE paths is CONFIRMED and keeps every path in `hits` so the trace is complete.

**Equivalent SQL** (for reference and for an [C] cross-check test; not the production path):
```sql
WITH flagged AS (SELECT supplier_id FROM supplier_flag WHERE status = 'active'),
part_stat AS (
  SELECT ps.part_id,
         CASE WHEN SUM(ps.supplier_id IN (SELECT supplier_id FROM flagged)) = COUNT(*) THEN 2  -- CONFIRMED
              WHEN SUM(ps.supplier_id IN (SELECT supplier_id FROM flagged)) > 0       THEN 1  -- POSSIBLE
              ELSE 0 END AS sev
  FROM part_source ps GROUP BY ps.part_id)
SELECT t.id, t.toy_id, t.finisher_id, COALESCE(MAX(p.sev), 0) AS sev
FROM toy t JOIN bom_line b ON b.toy_id = t.toy_id
JOIN part_stat p ON p.part_id = b.part_id
GROUP BY t.id;
```
Python was chosen over SQL because the same function serves the real state, the what-if (a hypothetical flag set never touches the DB), and the trace with alternatives. It is also unit-testable without a DB.

### 4.3 Caching and correctness when flags change
| Data | Mutable via API? | Strategy |
|---|---|---|
| Graph (toys, BOM, sources) | No (only `fairtoy db reset`) | Loaded once per process into `app.state.graph`, lazily on first use. `reset` is run with the server stopped, or `--reload` picks it up. |
| Active flags | Yes | **Read fresh on every request** (one indexed query, ≤ 50 rows). Never cached. |
| Exposure result | Derived | **Not cached.** Recomputed per request (under 10 ms). |

Because exposure is a pure function of (the static graph and the current flag set) and nothing derived is stored, there is **no invalidation logic and no stale state**. A flag change is visible on the next request by construction. If parts or toys ever become editable (§9), add a `graph_version` integer bumped on write and reload the graph when it changes. If profiling ever showed a need, memoize `compute_exposure` keyed on `(graph_version, frozenset(flagged))` with an LRU of 32 (that would cover previews too). It is not needed at this size.

**Rejected alternative:** materialising a `toy_exposure` table updated on flag and clear. It needs transactional recompute and invalidation on any data change, and it does nothing for the what-if case. It would be worth revisiting at roughly 1M BOM lines or with per-request latency SLOs.

### 4.4 Service responsibilities
- `ExposureService(graph_provider, flag_repo)`:
  - `evaluate(flagged=None) -> dict[int, ToyExposure]` uses the current flags when `None`.
  - `list_toys(scope, filters, sort, page)`, `summary(scope)`, `affected(scope, filters, sort, page)`, `preview(scope, add, remove)`.
  - Filtering, sorting and paging happen **in Python on the computed list** (305 rows). Status is not a column, so SQL paging would need the SQL path anyway.
- `FlagService.flag(sid, body)`, `.clear(sid, body)`, `.history(sid)`.
- `CatalogService` provides the toy detail BOM tree (one joined query: bom_line → part → part_source → supplier, factory, ordered), the supplier aggregates (counts from the Graph, which avoids N+1), and the finishers.

### 4.5 Idempotency and concurrency
| Situation | Behaviour |
|---|---|
| Flag an already-flagged supplier | `200`, `changed=false`, returns the existing active flag. The new reason is ignored (there is no silent overwrite; to change the reason, clear and re-flag). |
| Two concurrent flag POSTs | The partial unique index `ux_supplier_flag_active (supplier_id) WHERE status='active'` makes the second insert raise `IntegrityError`. The service catches it, re-reads, and returns `200 changed=false`. |
| Clear a flagged supplier | Sets `status='cleared'`, `cleared_at=now()`, `clear_note`. `200 changed=true`. |
| Clear an already-cleared supplier | `200 changed=false` with the latest cleared row. |
| Clear a never-flagged supplier | `409 SUPPLIER_NOT_FLAGGED`. The note would otherwise be silently dropped, and the UI never offers the action in this state. |
| Re-flag after a clear | A new row (new `id`); history keeps both. |

Concurrency non-concerns: one uvicorn worker, SQLite with the default journal, and sync endpoints on FastAPI's threadpool with `check_same_thread=False` and one session per request. Writes are single-row, so SQLite's database-level write lock is sufficient. There is no optimistic locking or ETag, and no lost-update risk beyond the double-flag case handled above.

---

## 5. Validation and errors [M]
- Path ids are validated by pattern in `Annotated[str, Path(pattern=r"^SUP-\d{3}$")]` and so on. A malformed id is a `422`, while a well-formed unknown id is a `404`. This keeps typos distinguishable from missing rows.
- Enums (`status`, `sort`) are `Literal`/`StrEnum`, so they appear as enums in OpenAPI and the generated TS types.
- Bodies use `model_config = ConfigDict(extra="forbid")`: unknown fields → 422, which catches frontend typos.
- `ApiError(status, code, message, details=None)` is raised from services and mapped by a single exception handler. Services never import FastAPI.

## 6. CORS and OpenAPI contract [M]
- **CORS:** `CORSMiddleware(allow_origins=settings.cors_origins, allow_methods=["GET","POST"], allow_headers=["*"], expose_headers=["Content-Disposition"])`. The frontend spec is also encouraged to use a Vite `server.proxy` for `/api → http://localhost:8000`. That way the browser is same-origin in dev and CORS is a safety net, not a requirement. Both settings are cheap, so keep both.
- **OpenAPI is the contract (decision: yes).** The frontend runs `openapi-typescript backend/openapi.json -o web/src/api/schema.d.ts` and uses `openapi-fetch`, which needs no codegen runtime classes. To make the generated types clean:
  - `generate_unique_id_function=lambda r: r.name` gives operation ids like `list_toys` and `flag_supplier`.
  - Every route declares `response_model` and error `responses={404: {"model": ErrorResponse}, ...}`.
  - `openapi.json` is committed (`make openapi`). A test asserts that the committed snapshot equals `app.openapi()` [S], so contract drift fails CI rather than surfacing in the browser.
- Swagger UI is at `/docs` for graders.

---

## 7. Testing strategy [M]

### 7.1 Fixtures (`conftest.py`)
```python
@pytest.fixture(scope="session")
def settings(tmp_path_factory):        # temp sqlite file, real CSVs from data/raw
    return Settings(database_url=f"sqlite:///{tmp_path_factory.mktemp('db')/'t.db'}", raw_data_dir=RAW)

@pytest.fixture(scope="session")
def seeded(settings):                  # run the real ingest once (~1s)
    reset_and_seed(settings); return settings

@pytest.fixture
def client(seeded):
    app = create_app(seeded)
    with TestClient(app) as c: yield c
    truncate_flags(seeded)             # flags are the only mutable table → cheap isolation
```
The engine unit tests use **hand-built `Graph` literals** (no DB). The API tests use the **real seeded data**, so the assertions below double as regression checks on ingestion.

### 7.2 Engine unit tests (pure, `test_exposure_engine.py`) [M]
Mini-graph: parts `A` (sole: S1), `B` (dual: S1, S2), `C` (sole: S3). Toys: `T1 = {A}`, `T2 = {B}`, `T3 = {C}`, `T4 = {A, B}`, plus two rows (`id` 5 and 6) sharing code `T5 = {B}`.

| # | flagged | expected |
|---|---|---|
| 1 | ∅ | all CLEAR, no hits |
| 2 | {S1} | T1 CONFIRMED; T2 POSSIBLE (alt S2); T3 CLEAR; T4 CONFIRMED with **2 hits** (A CONFIRMED, B POSSIBLE) |
| 3 | {S2} | T2 POSSIBLE (alt S1); T1 CLEAR |
| 4 | {S1, S2} | T2 CONFIRMED (both sources flagged) |
| 5 | {S1} | rows 5 and 6 (shared code) both POSSIBLE with identical hits |
| 6 | {S9} (unknown or no parts) | all CLEAR, no error |
| 7 | part with 2 sources from the same supplier, that supplier flagged | CONFIRMED |
| 8 | determinism | the same input twice gives equal output; hits are ordered by part_id |

### 7.3 Real-data checks (`api/test_exposure.py`), flag SUP-011 via the API first [M]
| Assertion | Value |
|---|---|
| `GET /exposure/summary` | CONFIRMED 158, POSSIBLE 21, CLEAR 126 (sum 305) |
| `…?finisher_id=FIN-003` | 24 / 4 / 9 |
| TOY-0122 (FIN-003) | CONFIRMED; trace has PRT-0060 via FAC-0049 CONFIRMED **and** PRT-0028 POSSIBLE with alternative SUP-040/FAC-0185 |
| TOY-0093 (FIN-003) | POSSIBLE via PRT-0028 only |
| TOY-0052 (FIN-003) | CONFIRMED with 3 paths (PRT-0375, PRT-0269, PRT-0028) |
| TOY-0036 FIN-008 row and FIN-004 row | same status and same trace; each lists the other in `bom_shared_with` |
| `preview?flag=SUP-040&finisher_id=FIN-003` | projected 33 / 2 / 2; TOY-0093 in `changed_toys` POSSIBLE→CONFIRMED; **DB flags unchanged afterwards** |
| clear SUP-011 | summary back to 0 / 0 / 305 CLEAR |
| flag SUP-038 | 201; summary unchanged (0 toys) |

### 7.4 API behaviour tests [M unless noted]
- Flag twice → 201 then 200 `changed=false`, with the reason unchanged and one active row in the DB.
- Clear when never flagged → 409. Clear twice → 200 then 200 `changed=false` [S]. Flag → clear → flag → history has 2 rows, newest first [S].
- Empty or whitespace reason → 422 with the `VALIDATION_ERROR` shape. Extra body field → 422.
- `GET /suppliers/SUP-999` → 404 `SUPPLIER_NOT_FOUND`. `GET /suppliers/xyz` → 422. `GET /toys?finisher_id=FIN-999` → 404.
- `/toys` paging: `limit=10&offset=30` with `finisher_id=FIN-003` → 7 items, `total=37`. `status=CLEAR` only returns CLEAR. `sort=-annual_revenue_usd` is monotonic.
- `/health` counts match the profiled facts (8/50/231/400/422/305/10463).
- [S] The OpenAPI snapshot matches. [C] CSV export has one row per path and the right header. [C] The SQL cross-check equals the Python engine for 5 random flag sets.

Target: about 30 tests that run in under 3 s.

---

## 8. Build plan and effort (backend share of about 3h)

| Order | Item | Tag | Est. |
|---|---|---|---|
| 1 | Skeleton: uv project, config, db, app factory, error handlers, CORS, `/health` | M | 10m |
| 2 | Models + seed (shared with 01; counted there) | M | (01) |
| 3 | `domain/exposure.py` + unit tests 7.2 | M | 20m |
| 4 | Graph repo + ExposureService; `/finishers`, `/toys`, `/exposure/summary`, `/exposure/toys` | M | 20m |
| 5 | `/toys/{id}` BOM tree; `/suppliers`, `/suppliers/{id}` | M | 15m |
| 6 | `POST /flag` (idempotent) + real-data API tests 7.3/7.4 | M | 10m |
| | **MUST subtotal** | | **≈75m** |
| 7 | Clear + history | S | 10m |
| 8 | `/exposure/preview` | S | 10m |
| 9 | `/meta/data-quality` (if 01 writes `IngestionIssue`) + OpenAPI snapshot test | S | 5m |
| 10 | CSV export, `/flags` audit log, `by_finisher`, demo-flag seed, SQL cross-check | C | 20m |

---

## 9. Deliberately left out
- **Auth, accounts, multi-tenancy.** These are out of scope per the brief. `finisher_id` is a *view scope*, not a security boundary, and any caller can see any finisher. This is stated in the README.
- **Write APIs for suppliers, parts, toys and BOMs (the "Finisher inputs…" part).** The CSV seed is the input channel. A CRUD surface doubles the build for little grading signal, and it would force graph-cache invalidation (§4.3).
- **Alembic migrations.** `create_all` + `db reset` is enough for a throwaway SQLite DB.
- **Async SQLAlchemy, Postgres, Docker.** These bring no benefit at 10k rows and one user.
- **Materialised exposure and background jobs** (§4.3 rejected alternative).
- **Factory-level flags.** Flags are per supplier as the brief says, and the trace still names the factory. Flagging a single factory is in Next steps.
- **Recall workflow or retailer notifications.** Alerting is out of scope, and there is no retailer data.
- **Quantity-weighted risk** (e.g. "7 LEDs from a flagged source"). `quantity` is shown in the trace but does not affect status, because the business rule halts the whole toy.

## 10. Next steps (after the take-home)
1. Factory-scoped flags (`SupplierFlag.factory_id` nullable): exposure would narrow to sources at that factory. The engine change is about 5 lines.
2. Allocation data (which source went into which batch or toy) to collapse POSSIBLE into CONFIRMED or CLEAR. This is the biggest real-world gap, and the data-quality report already names the 22 parts concerned.
3. A CSV and JSON upload API (`POST /imports`) reusing `ingest/` with a dry-run report, so finishers can self-serve data entry.
4. Auth plus a tenant boundary (finisher-scoped tokens), with flags split into a shared "evidence" record and finisher-level "acknowledgements".
5. Postgres, Alembic, and the SQL exposure path (§4.2) once BOMs reach millions of lines. Keep the Python engine for what-if.
6. Event log or webhooks on flag changes so retailer systems can consume them (currently out of scope).
