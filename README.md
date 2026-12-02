# FairToy

A working slice of FairToy for Finishers: see your toys and how they connect to parts, suppliers and factories, flag a supplier for child labour, and see exactly which toys are affected and why, traced from toy → part → supplier → factory.

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, SQLite by default, PostgreSQL supported and tested (`backend/`)
- **Frontend:** React 19, TypeScript, Vite, TanStack Query/Router/Table, shadcn/ui + Tailwind v4 (`web/`)
- **Spec:** the build follows [`specs/04-reconciled.md`](specs/04-reconciled.md). `01`–`03` are the data, backend and frontend proposals it reconciles.

## Run it

**Prerequisites**
- [uv](https://docs.astral.sh/uv/). It installs Python 3.12 for you (pinned in `backend/.python-version`).
- Node **22.12 or newer**, which Vite 8 requires. With nvm: `cd web && nvm install && nvm use` (reads `web/.nvmrc`).
- `make`, which is preinstalled on macOS and Linux.

**First run.** In one terminal:

```bash
make setup   # uv sync + npm install
make api     # API on http://localhost:8000, Swagger UI at /docs
```

In a second terminal:

```bash
make web     # app on http://localhost:5173 (proxies /api to :8000)
```

Open http://localhost:5173. On first start the API creates `backend/var/fairtoy.db` and loads `data/raw/*.csv` into it, so there is no separate seed step.

**Other commands**

| Command | What it does |
|---|---|
| `make test` | Backend tests (pytest, 70) and frontend tests (Vitest, 14). |
| `make test-postgres PG=postgresql+psycopg://user@localhost/db` | The same backend tests, with the API and seed tests on PostgreSQL. |
| `make seed` | Reloads the catalogue from `data/raw`, keeps flags, and reports what changed for flagged suppliers: factories that moved or disappeared, new factories, and toys whose status changed. A running API picks up the new catalogue on its next request. |
| `make reset` | Checks the CSVs, then deletes the database (flags too) and reloads it. Use it for a clean demo. |
| `make gen-api` | Regenerates `web/src/api/schema.d.ts` from the running API's OpenAPI. Run it after changing an API model. |
| `cd web && npm run build` | Type-checks and builds the frontend into `web/dist`. |

**Settings** (optional environment variables): `FAIRTOY_DB_FILE` (default `backend/var/fairtoy.db`), `FAIRTOY_RAW_DATA_DIR` (default `data/raw`), and `FAIRTOY_DATABASE_URL` to use PostgreSQL instead of SQLite (`uv sync --group postgres` installs the driver). The schema is created or migrated at startup; an older database is upgraded in place and keeps its flags.

**If something is off**
- *Port 8000 or 5173 in use:* stop the other process (`lsof -i :8000`).
- *`npm` fails with "Cannot find native binding" or Vite refuses to start:* Node is older than 22.12. Switch, then `rm -rf web/node_modules && make setup`.
- *The app shows "Can't reach the FairToy API":* `make api` isn't running.
- *Numbers in the demo below don't match:* earlier flags are still in the database. Run `make reset`.
- *A bad CSV:* `make seed` and `make reset` stop with the file, line and reason (for example `toys.csv line 2: retail_price_usd is empty`) and leave the database as it was.




## Assignment Data Pipeline

The solution extends the existing FairToy application with a small data engineering pipeline and analytical reporting layer.

### Architecture

The pipeline follows this flow:

1. **Sources:** Existing catalogue CSV files, child-labour API responses, and factory inspection CSV files.
2. **Raw layer:** Labour API responses and inspection files are stored under `data/warehouse/raw/`. The original catalogue CSV files remain under `data/raw/`.
3. **Processing:** Data is validated, cleaned, standardized and deduplicated.
4. **Analytical warehouse:** Dimensions and fact tables are stored in a separate SQLite database.
5. **Reporting:** FastAPI exposes supplier risk, toy risk and historical trends. The existing React application displays these reports.

![FairToy End-to-End Data Engineering Architecture](docs/fairtoy-architecture.png)

### Run the complete pipeline

From the project root:

```bash
make pipeline
```

The command processes the available source data, updates analytical dimensions and facts, and calculates supplier and toy risk.

It can be run repeatedly without duplicating existing analytical records.

### Run with Docker Compose

Prerequisite: Docker Desktop or Docker Engine with Docker Compose.

```bash
docker compose up --build
```

Open:

- Frontend: http://localhost:5180
- Backend API documentation: http://localhost:8010/docs
- Analytics API: http://localhost:8010/api/analytics/reports

The Analytics page is available inside the application at:

`http://localhost:5180/f/FIN-001/analytics`

### Analytical model

Dimensions:

- `dim_supplier`
- `dim_factory`
- `dim_toy`

Facts:

- `fact_factory_labour`
- `fact_inspection`
- `fact_supplier_risk`
- `fact_toy_risk`

Risk assessments are stored by date to preserve assessment history.

### Reports

The Analytics page displays:

- Supplier risk
- Toy risk
- Historical risk trends

API endpoint: `GET /api/analytics/reports`.

### Data limitations

The supplied repository did not include the operational PostgreSQL connection details or the original external source data needed to connect all three sources.

For the local demonstration:

- The existing catalogue CSV files are used.
- A local mock child-labour API provides three synthetic responses.
- A clearly labelled synthetic inspection CSV provides two records.
- PostgreSQL extraction code is included but requires a real database connection.

The current local dataset has no active supplier flags and only one risk assessment date. Therefore, all current toy risk records are CLEAR, and meaningful multi-date trends require additional source data and assessments.







### Two-minute demo

Start from a clean database (`make reset`), then:

1. Open Arbor & Finch (FIN-004). Go to **Suppliers**, search "kalpa" and open **Kalpa Works**.
2. **Report child labour…** The dialog previews the impact (19 Confirmed, 3 Possible) and the 7 other finishers' catalogues it also changes. Enter the evidence and confirm. The flag is **Reported** until another finisher verifies it.
3. The flag panel shows 19 Confirmed / 3 Possible, and the nav badges update. Open **Response plan** (the toast links to it): retailers halt all Arbor & Finch orders until 19 toys are recalled, **one** purchase-record check (PRT-0028, LED array) settles all 3 Possible toys, and of 10 affected parts, 2 can switch to a supplier already on record while 8 need a new one. **Compare options** on any part lists unflagged suppliers that make that type of part.
4. **Marble Rover (TOY-0220)** has two Confirmed lines and one Possible line. The Possible line shows both sources of the dual-sourced part.
5. **Comet Fort (TOY-0092)** is only Possible. It is also sold by FIN-001 under the same toy id and the same bill of materials.
6. Switch the finisher to Kestrel Play: Kalpa Works now offers **Verify report…** (Arbor & Finch can only retract its own report). Verify it, then **Request clearance…**. Switch to a third finisher to **Confirm clearance**. Everything returns to Clear, and the history keeps every step.
7. Open **Bao Sheng Group**: its two probable sister companies are listed, can be reported together, and are never suggested as replacements while it is flagged.
8. On the Response plan, **Retailer notice** gives the text to send and a CSV.

## What the assignment asks for, and where it is

| Requirement | Where |
|---|---|
| See toys and how toys, parts and suppliers relate | **Toys** list, then a toy's page: every part, its quantity and each source's supplier and factory. Supplier pages show the reverse view. |
| Flag a supplier for child labour | Supplier page, **Flag for child labour…** (reason required, impact preview first). |
| See affected toys, traced back to the supplier | **Response plan**, the toys list filtered by status or supplier, and each toy's trace: toy, part, source, flagged supplier. |

## How the data is modelled (and why)

The CSVs look like an export, and four things in them drive the design:

| In the data | Decision |
|---|---|
| `part_id` repeats: 22 parts have two (supplier, factory, cost) rows | A part is a **spec** (`part`). Each row is a **source** (`part_source`). The BOM only names the part, so we can't know which source went into a toy. |
| `toy_id` repeats across finishers (5 toys, e.g. TOY-0036 for FIN-004 and FIN-008) | `toy` is the **design** and owns the BOM. `finisher_toy` is a finisher's **offering**, with its own price and volume, keyed `(finisher_id, toy_id)`. |
| `parts.supplier_id` duplicates `factory.supplier_id` | Checked at seed (it always agrees), then dropped. The supplier comes from the factory. |
| Unit costs sum to more than the retail price for every toy (3.9×–155×) | No cost or margin figures anywhere. Unit cost is shown raw, as supplied. |

Also: SUP-038 has no factories or parts (loaded, flaggable, affects nothing). Six factories have no address (shown as "address missing"). Money is stored as integer cents.

**Exposure rule.** For each BOM line, count how many of the part's sources come from flagged suppliers:
- **Confirmed:** every source is flagged, so the toy certainly contains a flagged part. Retailers halt it.
- **Possible:** some sources are flagged but not all. The toy *might* contain one, so check purchase records.
- **Clear:** no source is flagged.

A toy takes its worst line. Confirmed and Possible are never added together.

**Computed on read.** `backend/src/fairtoy/domain/exposure.py` is a pure function of (supply graph, flagged supplier set), with no database code, and runs in milliseconds. The catalogue is loaded once per process and flags are read fresh on every request, so nothing derived is stored and nothing goes stale. The same function powers the flag preview, which runs it with and without the supplier.

**A flag is an allegation, so it has owners and a review.** One finisher reports it with evidence. It counts for every finisher straight away (retailers act on a credible report), shown as *Reported, not yet verified*. Then:
- **Verify:** a different finisher confirms it with its own evidence.
- **Retract:** while unverified, only the reporter can retract it.
- **Clear:** a verified flag needs two finishers, one to request clearance with the evidence and a different one to confirm.

The rules are enforced in the API with conditional updates, so two concurrent clicks cannot both win. There are no logins (out of scope), so the "acting finisher" is the one selected in the app: this models the four-eyes rule, it does not secure it. Rows are never deleted; the flag row and its timestamps are the audit trail. A partial unique index allows one open flag per supplier.

**A flag covers the supplier and the factories it had when reported.** Those factories are recorded with the flag and stay flagged if a later catalogue moves them to another supplier id, so a re-registration cannot silently turn toys from Confirmed to Clear. New factories of a flagged supplier are covered through the supplier. `make seed` prints both kinds of change and every toy whose status changed.

**Probable sister companies.** 14 groups of suppliers share a name apart from the last word, for example Keyuan Works / Keyuan Fabrication / Keyuan Manufacturing and Aequs Works / Aequs Group / Aequs Fabrication (the brief's own examples). The data has no ownership field, so this is a heuristic, kept in one function (`group_key` in `domain/catalogue.py`) that real ownership data would replace. Sister companies are shown on the supplier page, can be reported together, are flagged as a risk on the Response plan, and are never suggested as replacements while a sibling is flagged.

## Code layout (backend)

Requests go **routes → service → repository**, and each layer only knows the one below it:

| Layer | Files | Job |
|---|---|---|
| Routes | `api/routes.py`, `api/schemas.py`, `api/errors.py` | HTTP only: parse, call one service method, return a schema, map errors to the envelope. |
| Wiring | `api/deps.py`, `api/app.py` | Composition: one database session per request, handed to the repositories. The service never sees it. |
| Service | `services.py` | Business rules: exposure, the flag lifecycle and its two-finisher rules, sister companies, suggestions, the retailer notice. No SQLAlchemy, no models, no sessions. |
| Repositories | `repositories/` | The data source: every query and write, transactions, and database errors turned into domain errors (`OpenFlagExists`, `FlagChanged`, `OrphanedFlags`). Returns plain records, never ORM objects. |
| Domain | `domain/` | Pure code and records: the exposure engine, the catalogue and supply graph, flag state. |
| Database | `models.py`, `db.py` | Tables, schema creation and migration, and the SQLite/PostgreSQL differences. |
| Import | `seed.py`, `cli.py` | CSV parsing, validation and the change report; writes go through the catalogue repository. |

`tests/test_architecture.py` fails if the service or domain code imports SQLAlchemy, the models or `db`, or if routes reach past the service.

## What's built

- **Response plan** (`/f/{finisher}`): the first-hour view after a flag. One flag can mark most of a finisher's toys, and retailers halt *all* of its orders until the confirmed ones are recalled. So the page says what is affected and what to do about it, in order:
  1. **Recall** the Confirmed toys. There's no doubt about them, and recalling them is what lifts the halt.
  2. **Check purchase records** for the parts behind Possible toys. These are grouped by part, so one check settles every toy that uses it.
  3. **Re-source** each affected part. If another supplier already makes the same part, the plan says to switch to it. Otherwise it suggests unflagged suppliers that make the same type of part (by part name), ranked by whether you already buy from them and then by closest unit cost, and notes that they must be qualified first.
- **Design:** shadcn/ui on Tailwind v4 with Geist and Geist Mono. The palette is neutral, and red, amber and green are used only for status, always paired with an icon and a word. Status reads quietly in table rows and as a pill only at the top of a page. There is one table frame and one radius, and the light, dark and system themes are switched from the header.
- **Pagination:** the toys and suppliers lists show 15 rows a page, with the page in the URL. Lists inside a page use "Show more".
- **Toys list:** status, revenue and units; filters for status, supplier and search; sorting by severity. Filters live in the URL.
- **Toy detail:** an indented trace tree. Confirmed lines have a solid rail and Possible lines a dashed rail. Each source shows supplier, factory, address and unit cost. Shared toy ids are marked.
- **Suppliers list and detail:** the flag panel shows per-supplier Confirmed/Possible counts. Also shown: factories, parts (dual-sourced marked), the finisher's toys that use the supplier, and flag history.
- **Report and review:** report with evidence (optionally with sister companies), verify, retract, request and confirm clearance. The report dialog previews the impact on this catalogue and on every other finisher's. The supplier page shows who reported, who verified, which factories the flag covers, and the full history.
- **Retailer notice:** on the Response plan, a ready-to-send text (recall list, toys on hold pending a purchase-record check, how many are unaffected, whether each flag is verified) and a CSV.
- **API:** 15 endpoints (below). Every failure, including unknown routes and crashes, returns `{"error": {"code", "message", "details"}}`. A crash returns an error id that matches the server log line and never exposes internals. Frontend types are generated from the OpenAPI document.
- **CSV loading:** every value is checked before the database is touched (types, ranges, duplicate keys, references between files, encoding). A problem stops the load with the file, line and reason, and the whole reload runs in one transaction.

### API

| Method | Path | Returns |
|---|---|---|
| GET | `/api/health` | `{"status": "ok"}` |
| GET | `/api/finishers` | Finishers with toy counts |
| GET | `/api/finishers/{id}/summary` | Confirmed / Possible / Clear counts, units and revenue; impact per flagged supplier |
| GET | `/api/finishers/{id}/action-plan` | Toys to recall, parts to check, parts to re-source with ranked alternatives |
| GET | `/api/finishers/{id}/toys` | Toys with status, sorted by severity then revenue |
| GET | `/api/finishers/{id}/toys/{toy_id}` | One toy with its bill of materials and every source |
| GET | `/api/finishers/{id}/suppliers` | Suppliers with flag state and how many of this finisher's toys use them |
| GET | `/api/finishers/{id}/suppliers/{supplier_id}` | Factories, parts, toys using it, flag history |
| GET | `/api/finishers/{id}/suppliers/{supplier_id}/flag-preview?also=…` | Before/after counts if this supplier (and listed sister companies) were flagged, plus the other finishers it changes. Writes nothing |
| GET | `/api/finishers/{id}/retailer-notice` (and `.csv`) | The notice for retailers, as JSON with ready text, or as CSV |
| POST | `/api/suppliers/{supplier_id}/flag` | Report with `{reason, flagged_by_finisher_id, also_flag}`; 409 if already flagged |
| POST | `/api/suppliers/{supplier_id}/flag/verify` | Verify with `{finisher_id, note}`; 403 if the reporter tries |
| POST | `/api/suppliers/{supplier_id}/flag/clear` | `{finisher_id, clear_note}`: the reporter retracts an unverified report; otherwise the first call requests clearance and a different finisher's call confirms it; 403/409 otherwise |
| GET | `/api/analytics/reports` | Supplier risk, toy risk and historical trend reports |

Full schemas are at http://localhost:8000/docs.
