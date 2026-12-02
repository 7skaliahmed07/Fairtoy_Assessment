# 03 — Frontend spec (React)

Status: draft for reconciliation with `01-data.md` and `02-backend.md`.
Budget: ~1.25 h of the ~3 h build. Everything below is tagged **MUST / SHOULD / COULD**.
Anything tagged COULD is cut first; MUST alone produces a working, defensible app.

---

## 0. Baseline and stack decisions

| Concern | Decision | Why |
|---|---|---|
| Framework | React 18 + TypeScript + Vite (`npm create vite@latest web -- --template react-ts`) | Given baseline. |
| Server state | TanStack Query v5 | Given. Cache keys + invalidation are the whole "flag → everything updates" story. |
| Routing | React Router v6 (`createBrowserRouter`) | Given. Finisher lives in the path (see §2). |
| Styling | **Plain CSS: one `tokens.css` (custom properties) + CSS Modules per component. No UI library.** | Zero config in Vite, no class-name soup to review, no theme to fight. The app is tables, badges, one tree and one dialog; a component library would cost more setup time than it saves. Tailwind is a fine alternative but adds config + a second vocabulary for graders to read. |
| Dialog | Native `<dialog>` with `showModal()` | Free focus trap, `Esc` to close, `::backdrop`, top-layer. No Radix needed. |
| Tables | Hand-rolled `<DataTable>` (sort/filter/search client-side) | Max ~42 toys/finisher, 50 suppliers: client-side is instant. TanStack Table is overkill. |
| HTTP | `fetch` wrapper `api.ts` (base `http://localhost:8000/api`, from `import.meta.env.VITE_API_URL`) | One file, throws `ApiError {status, detail}` so Query gets errors. |
| Tests | Vitest + React Testing Library + MSW v2 + `@testing-library/user-event` | Given. |
| Charts | None in MUST. Impact is shown as numbers, not charts. | Numbers are what a compliance person copies into an email. |

No global state library: server state = TanStack Query, UI state = component `useState`, navigation state (finisher, filters, sort) = URL.

---

## 1. User and jobs-to-be-done

**Persona: Dana, Responsible Sourcing Lead at Arbor & Finch (FIN-004, 42 toys).** Gets a tip (audit report, NGO email) that a supplier uses child labour. Needs to act within the hour because retailers halt *all* orders from a finisher shipping child-labour parts.

| # | Job | Screen |
|---|---|---|
| J1 | "Which of my toys are exposed right now, and how much money is at stake?" | Dashboard |
| J2 | "Find supplier Kalpa Works and see what it makes for us." | Suppliers list → Supplier detail |
| J3 | "Before I flag: what will this do to my catalogue?" | Flag dialog (impact preview) |
| J4 | "Flag it, with the reason recorded." | Flag dialog (confirm) |
| J5 | "Show me the affected toys, and prove *why* each one is affected." | Toys list (filtered) → Toy detail trace |
| J6 | "The tip was wrong — clear the flag, with a note." (secondary) | Supplier detail → Clear dialog |
| J7 | "Who flagged/cleared this and when?" (secondary) | Supplier detail → History |
| J8 | "Can I trust this data?" (secondary) | Data quality page |

**Primary flow (the demo script)** with real data:
1. Open `/` → redirected to `/f/FIN-001` (first finisher). Switch finisher to **Arbor & Finch**.
2. Dashboard: 0 suppliers flagged, all 42 toys Clear.
3. Suppliers → search "kalpa" → **SUP-011 Kalpa Works** (6 factories, 10 parts, used in 22 of your toys).
4. Click **Flag supplier…** → preview: *19 toys Confirmed, 3 toys Possible*, units/year and revenue at risk.
5. Enter reason → **Flag Kalpa Works**.
6. Land on supplier page with banner; click "View 22 affected toys" → Toys list filtered to affected.
7. Open **TOY-0220 Marble Rover** → trace shows two Confirmed paths (PRT-0039 ×8, PRT-0060 ×1) and one Possible path (PRT-0269 ×1, dual-sourced).
8. Open **TOY-0092 Comet Fort** → only Possible: PRT-0028 *LED array* ×5, sourced from Kalpa Works (FAC-0051 Ningbo, China) **or** Anhui Manufacturing (FAC-0185 Dongguan, China).

---

## 2. Information architecture and routes

The finisher is a **path segment**, not a query param or context: every link is shareable, back/forward works, and the toy route is unambiguous for the 5 toy_ids shared by two finishers (TOY-0028, 0036, 0092, 0108, 0270).

| Route | Screen | Tier |
|---|---|---|
| `/` | Redirect to `/f/{first finisher id}` (or last used, from `localStorage`) | MUST |
| `/f/:finisherId` | Dashboard / exposure overview | MUST |
| `/f/:finisherId/toys?status=&q=&sort=` | Toys list | MUST |
| `/f/:finisherId/toys/:toyId` | Toy detail + trace | MUST |
| `/f/:finisherId/suppliers?flag=&q=&sort=` | Suppliers list | MUST |
| `/f/:finisherId/suppliers/:supplierId` | Supplier detail (+ flag panel, history) | MUST |
| (modal over supplier detail, not a route) | Flag dialog / Clear dialog | MUST |
| `/f/:finisherId/data-quality` | Data quality report | SHOULD |
| `*` | Not found (with link home) | MUST (5 lines) |

Suppliers are global entities, but they are viewed *through* a finisher: counts ("used in N of your toys") are finisher-scoped. Unknown `finisherId` → "Finisher FIN-099 not found" + picker.

### Global shell (every screen)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ FairToy   Finisher: [Arbor & Finch (FIN-004)        ▾]     ⚑ 1 supplier flagged│
├──────────────────────────────────────────────────────────────────────────────┤
│ Overview | Toys | Suppliers | Data quality                                   │
├──────────────────────────────────────────────────────────────────────────────┤
│ Breadcrumb: Arbor & Finch › Suppliers › Kalpa Works                          │
│                                                                              │
│   <screen>                                                                   │
└──────────────────────────────────────────────────────────────────────────────┘
```
Changing the finisher select navigates to the **same section** under the new finisher (`/f/FIN-008/toys`), dropping entity ids (a toy may not belong to the new finisher). The "⚑ N flagged" pill links to `suppliers?flag=flagged`.

### 2.1 Dashboard — `/f/:finisherId` (MUST)

```
Exposure overview — Arbor & Finch
Retailers halt all orders while any toy is Confirmed.

┌─ ✖ CONFIRMED ─────────┐ ┌─ ◐ POSSIBLE ──────────┐ ┌─ ✓ CLEAR ─────────────┐
│ 19 toys               │ │ 3 toys                │ │ 20 toys               │
│ 40.6M units/yr        │ │ 7.7M units/yr         │ │ 52.4M units/yr        │
│ $1.60B revenue/yr     │ │ $373M revenue/yr      │ │ $1.94B revenue/yr     │
│ [View toys →]         │ │ [View toys →]         │ │ [View toys →]         │
└───────────────────────┘ └───────────────────────┘ └───────────────────────┘

Flagged suppliers (1)                                          [All suppliers →]
┌───────────────────┬──────────────┬───────────┬──────────┬──────────────────┐
│ Supplier          │ Flagged      │ Confirmed │ Possible │ Reason           │
├───────────────────┼──────────────┼───────────┼──────────┼──────────────────┤
│ ⚑ Kalpa Works     │ 26 Oct 14:32 │ 19 toys   │ 3 toys   │ Audit report …   │
│   SUP-011         │              │           │          │                  │
└───────────────────┴──────────────┴───────────┴──────────┴──────────────────┘

Top exposed toys by revenue (5)                                 [All toys →]
 ✖ Tidal Camp  TOY-0192   1,564,115 units/yr   $127.9M/yr   via Kalpa Works
 ...
```
Empty state (no flags): big ✓ card "No flagged suppliers. All 42 toys are clear." + "Go to suppliers to flag one."
Numbers above are the real result of flagging SUP-011 for FIN-004 (computed from the raw CSVs); the UI takes them from the API. Confirmed and Possible totals are **never summed** into one headline number.

### 2.2 Toys list — `/f/:finisherId/toys` (MUST)

```
Toys — Arbor & Finch (42)
[Search name or id…      ]  Status: (All 42) (✖ Confirmed 19) (◐ Possible 3) (✓ Clear 20)

┌────────────┬───────────────────┬──────────────┬─────────────┬──────────────┬───────────────┐
│ Status ▾   │ Toy               │ Units/yr ⇅   │ Price ⇅     │ Revenue/yr ⇅ │ Flagged via   │
├────────────┼───────────────────┼──────────────┼─────────────┼──────────────┼───────────────┤
│ ✖ Confirmed│ Marble Rover      │ 1,906,062    │ $21.56      │ $41.1M       │ Kalpa Works   │
│            │ TOY-0220          │              │             │              │ 3 parts       │
│ ◐ Possible │ Comet Fort  ⧉     │ 1,879,122    │ $12.36      │ $23.2M       │ Kalpa Works   │
│            │ TOY-0092          │              │             │              │ 1 part        │
│ ✓ Clear    │ Harvest Cottage ⧉ │ 2,371,792    │ $12.34      │ $29.3M       │ —             │
└────────────┴───────────────────┴──────────────┴─────────────┴──────────────┴───────────────┘
⧉ = "Also sold by another finisher (shares one bill of materials)" (tooltip + sr text)
```
- Default sort: status severity (Confirmed > Possible > Clear), then revenue desc.
- Row is a link (whole row clickable, but the toy name is the real `<a>` for keyboard/screen readers).
- Filter chips and search are written to the URL (`?status=confirmed&q=rover&sort=-revenue`).
- Empty filtered state: "No toys match ‘xyz’. [Clear filters]".

### 2.3 Toy detail + trace — `/f/:finisherId/toys/:toyId` (MUST)

**Visualisation decision: indented tree (toy → BOM line → source → supplier/factory), with affected branches first and clean branches collapsed.**
- *Path list* alone hides the BOM context (you can't see the other 30 parts or quantities).
- *Graph* (react-flow/d3) costs ≥30 min, renders poorly with ~34 parts, and is hard to make keyboard/screen-reader accessible.
- A tree is a `<ul>` with native semantics, matches the domain (toy *contains* parts *sourced from* factories), and the dual-source fork is literally visible as two children under one part.

```
Arbor & Finch › Toys › Marble Rover

Marble Rover  TOY-0220                                         ✖ CONFIRMED
$21.56 · 1,906,062 units/yr · $41.1M revenue/yr · 34 parts in BOM
ⓘ This toy contains at least one part that can only come from a flagged supplier.

Why is this toy affected?  (3 of 34 parts)
┃ ✖ PRT-0039  <part name>  × 8 per toy              CONFIRMED · single source
┃    └─ ⚑ Kalpa Works (SUP-011) · FAC-00xx <factory>, <city>, <country>
┃ ✖ PRT-0060  <part name>  × 1 per toy              CONFIRMED · single source
┃    └─ ⚑ Kalpa Works (SUP-011) · FAC-00xx ...
┆ ◐ PRT-0269  <part name>  × 1 per toy              POSSIBLE · 1 of 2 sources flagged
┆    ├─ ⚑ Kalpa Works (SUP-011) · FAC-00xx ...          flagged
┆    └─ ✓ <other supplier> (SUP-0xx) · FAC-0xxx ...     not flagged
┆    ⓘ The BOM doesn't say which source supplied this toy's units.

All other parts (31)  [▸ Show]                                   ✓ not affected
   PRT-0176  …  × 4   ✓ <supplier> · <factory>, <city>, <country>
   PRT-0081  …  × 2   ✓ <supplier> · ⚠ <factory> — address missing, Malaysia
```
Possible-only example (TOY-0092 Comet Fort, shared toy):
```
Comet Fort  TOY-0092                                           ◐ POSSIBLE
⧉ Also sold by another finisher under the same toy id. It uses the same bill of materials.

┆ ◐ PRT-0028  LED array  × 5 per toy               POSSIBLE · 1 of 2 sources flagged
┆    ├─ ⚑ Kalpa Works (SUP-011) · FAC-0051 Kalpa Works — Ningbo Plant, Ningbo, China   $6.10
┆    └─ ✓ Anhui Manufacturing (SUP-040) · FAC-0185 Anhui Manufacturing — Dongguan Plant, Dongguan, China   $7.41
```
**How Confirmed vs Possible paths are rendered (exact rules):**
| Path state | Left rail | Icon + text | Source rows |
|---|---|---|---|
| CONFIRMED (every source of the part is flagged) | solid 4px rail, `--status-confirmed` | ✖ "CONFIRMED · single source" or "· all 2 sources flagged" | each flagged source shows ⚑ + "flagged" |
| POSSIBLE (≥1 flagged source, ≥1 clean source) | **dashed** 4px rail, `--status-possible` | ◐ "POSSIBLE · 1 of 2 sources flagged" | flagged source ⚑ "flagged", clean source ✓ "not flagged" |
| CLEAR | no rail, muted text | ✓ (only in collapsed group) | ✓ |

Rail style (solid vs dashed) + icon + text means it's readable in greyscale and by screen readers. Affected BOM lines are sorted Confirmed first, then Possible, then part_id. Supplier and factory names link to the supplier detail. Quantity is always shown as "× N per toy".
Missing address → "⚠ address missing" + country only (never a blank cell).

Tier: affected section + collapsed clean parts = MUST; per-source unit cost = SHOULD; "expand all / copy trace as text" = COULD.

### 2.4 Suppliers list — `/f/:finisherId/suppliers` (MUST)

```
Suppliers (50)
[Search name, id, country…   ]  Show: (All) (⚑ Flagged 1) (Used by Arbor & Finch 31) (Not used)

┌──────────────┬─────────────────────────┬────────┬───────────┬───────┬───────────────┬────────────┐
│ Flag         │ Supplier                │ HQ     │ Factories │ Parts │ Your toys ⇅   │            │
├──────────────┼─────────────────────────┼────────┼───────────┼───────┼───────────────┼────────────┤
│ ⚑ Flagged    │ Kalpa Works  SUP-011    │ …      │ 6         │ 10    │ 22            │ [View]     │
│ — Not flagged│ Anhui Manufacturing     │ …      │ …         │ …     │ 25            │ [View]     │
│ — Not flagged│ Sunrise Group  SUP-038  │ …      │ 0         │ 0     │ 0  ⓘ no parts │ [View]     │
└──────────────┴─────────────────────────┴────────┴───────────┴───────┴───────────────┴────────────┘
```
- "Your toys" = toys of the selected finisher that use any part sourced from this supplier.
- Default sort: flagged first, then "Your toys" desc (most consequential suppliers on top).
- Flag action is **not** in the row (avoid accidental flagging from a list); it lives on the detail page. Row has only a "View" link.

### 2.5 Supplier detail — `/f/:finisherId/suppliers/:supplierId` (MUST)

```
Arbor & Finch › Suppliers › Kalpa Works

Kalpa Works  SUP-011   HQ: <country>
┌─ Flag status ──────────────────────────────────────────────────────────────┐
│ — Not flagged                                                              │
│ Used in 22 of Arbor & Finch's toys (10 parts, 6 factories).                │
│                                              [ ⚑ Flag for child labour… ]  │
└────────────────────────────────────────────────────────────────────────────┘
   — after flagging —
┌─ Flag status ─────────────────────────────────────────── (red-tinted) ─────┐
│ ⚑ FLAGGED for child labour · 26 Oct 2026, 14:32                            │
│ Reason: "Audit report AR-2026-114, Ningbo plant, minors on line 3."        │
│ Arbor & Finch: ✖ 19 toys Confirmed · ◐ 3 toys Possible   [View affected →] │
│                                              [ Clear flag… ]               │
└────────────────────────────────────────────────────────────────────────────┘

Factories (6)
 FAC-0048  Kalpa Works — Rayong Plant    <address>, Rayong, Thailand
 FAC-0051  Kalpa Works — Ningbo Plant    <address>, Ningbo, China
 ...       (⚠ address missing — shown for e.g. FAC-0032 Pacific Components — Shenzhen Plant)

Parts supplied (10)
 PRT-0028  LED array        FAC-0051  $6.10   ◐ dual-sourced (also Anhui Manufacturing)
 PRT-0031  packaging insert FAC-0048  $x.xx   single source
 ...

Your toys using this supplier (22)    [status column reflects current flags]
 ✖ Marble Rover TOY-0220 · via PRT-0039, PRT-0060, PRT-0269
 ◐ Comet Fort   TOY-0092 · via PRT-0028
 ...

History (SHOULD)
 26 Oct 2026 14:32  Flagged  "Audit report AR-2026-114 …"
 25 Oct 2026 09:10  Cleared  "Remediation verified by third-party audit"
```
Dual-sourced marker on the part line matters: it's why the toy list will show Possible.
"Factories" for duplicate names within a supplier (two "Everstar Group — Penang Plant") always show factory_id + address so they are distinguishable.

### 2.6 Flag dialog (MUST; preview = MUST, it is the core of J3)

Opened from the supplier detail page. Two-step, single modal:

```
┌─ Flag Kalpa Works for child labour? ──────────────────────────── [✕] ┐
│                                                                      │
│ If you flag this supplier, Arbor & Finch will have:                  │
│                                                                      │
│   ✖ 19 toys CONFIRMED     40.6M units/yr   $1.60B revenue/yr          │
│     These toys contain a part that only Kalpa Works supplies.        │
│     Retailers will halt orders until they are recalled.              │
│                                                                      │
│   ◐ 3 toys POSSIBLE       7.7M units/yr    $373M revenue/yr           │
│     These toys use a part that Kalpa Works and another supplier      │
│     both make. We can't tell which one went into your toys.          │
│     Check with your sourcing records.                                │
│                                                                      │
│   Change vs now: +19 Confirmed, +3 Possible                          │
│   [▸ Show the 22 toys]                                               │
│                                                                      │
│ Reason (required, shown in history)                                  │
│ ┌──────────────────────────────────────────────────────────────────┐ │
│ │ e.g. Audit report AR-2026-114, Ningbo plant                       │ │
│ └──────────────────────────────────────────────────────────────────┘ │
│ 0 / 500                                                              │
│                                                                      │
│ This flag applies to Kalpa Works for every finisher on FairToy.      │
│                                                                      │
│                              [ Cancel ]  [ ⚑ Flag Kalpa Works ]       │
└──────────────────────────────────────────────────────────────────────┘
```
- Preview loads when the dialog opens (`GET …/flag-preview`). Spinner text: "Calculating impact…". If preview fails: show the error + "You can still flag; impact will be calculated after." (flag button stays enabled; preview is advisory).
- Primary button disabled until reason has ≥ 5 non-space chars. Error text under field on submit attempt: "Add a reason so others know why this supplier was flagged."
- Submit → button shows "Flagging…", disabled, dialog not closable until resolved. On success: close, toast "Kalpa Works flagged. 19 toys confirmed, 3 possible." with link "View affected toys", focus returns to the Flag status panel heading.
- On 409 (already flagged by someone else): "Kalpa Works was already flagged. Showing the latest status." → refetch, close.
- If preview shows 0 toys for this finisher: copy becomes "None of Arbor & Finch's toys use Kalpa Works. Flagging still records it for other finishers."

**Clear dialog** (MUST, smaller): title "Clear the flag on Kalpa Works?", body "Toys will be recalculated. Toys that are only affected by Kalpa Works will go back to Clear.", required "Note (required, shown in history)", buttons "Cancel" / "Clear flag". No preview (COULD: reuse preview endpoint with `action=clear`).

### 2.7 Data quality — `/f/:finisherId/data-quality` (SHOULD)

Read-only report from `GET /data-quality`. Purpose: shows graders the modelling choices and tells the user why "Possible" exists.

```
Data quality
These issues were found when the source files were loaded. They affect how exposure is calculated.

⚠ 22 parts are dual-sourced                                       [▸ list]
   The bill of materials names the part but not the supplier, so a flag on one
   source makes toys POSSIBLE, not CONFIRMED.
   PRT-0028 LED array — Kalpa Works (FAC-0051, $6.10) / Anhui Manufacturing (FAC-0185, $7.41)
   ...
⚠ 5 toy ids are used by two finishers                             [▸ list]
   They share one bill of materials. Exposure is shown per finisher.
   TOY-0036 Harvest Cottage — Vega Playthings, Arbor & Finch
   ...
⚠ 6 factories have no street address or city                     [▸ list]
   FAC-0032 Pacific Components — Shenzhen Plant (China) ...
ⓘ 1 supplier has no factories or parts: Sunrise Group (SUP-038)
ⓘ Factory names repeat within a supplier; use the factory id.
```
Rendered generically: the backend returns `issues: [{code, severity, title, explanation, count, rows[]}]`; the page maps over it (no per-issue components). If the backend returns a different shape, render title + count only.

---

## 3. API contract the frontend assumes

Proposed paths; the reconciler aligns names with `02-backend.md`. Only the **fields** matter to the UI. All money is USD as numbers (floats ok), all ids are strings.

```ts
type Status = 'CONFIRMED' | 'POSSIBLE' | 'CLEAR';
type Finisher = { finisher_id: string; finisher_name: string; hq_country: string };

// GET /finishers
// GET /finishers/{fid}/exposure-summary
type ExposureSummary = {
  finisher_id: string;
  counts: Record<Status, number>;
  units_per_year: Record<Status, number>;
  revenue_per_year: Record<Status, number>;      // units × retail_price
  flagged_suppliers: { supplier_id; supplier_name; flagged_at; reason; confirmed_toys; possible_toys }[];
};

// GET /finishers/{fid}/toys
type ToyRow = {
  toy_id; toy_name; retail_price_usd: number; units_per_year: number; revenue_per_year: number;
  status: Status; flagged_supplier_ids: string[]; affected_part_count: number;
  shared_with_finisher_ids: string[];            // non-empty for the 5 shared toy ids
};

// GET /finishers/{fid}/toys/{toy_id}
type ToyDetail = ToyRow & { bom: BomLine[] };
type BomLine = { part_id; part_name; quantity: number; status: Status; sources: Source[] };
type Source = {
  supplier_id; supplier_name; supplier_flagged: boolean;
  factory_id; factory_name; address_line: string|null; city: string|null; country: string;
  unit_cost_usd: number;
};

// GET /suppliers?finisher_id=FIN-004
type SupplierRow = {
  supplier_id; supplier_name; hq_country; flagged: boolean; flagged_at: string|null;
  factory_count: number; part_count: number; finisher_toy_count: number;
};
// GET /suppliers/{sid}?finisher_id=FIN-004
type SupplierDetail = SupplierRow & {
  current_flag: { reason: string; flagged_at: string } | null;
  factories: Factory[];
  parts: { part_id; part_name; factory_id; unit_cost_usd; other_source_supplier_ids: string[] }[];
  toys: { toy_id; toy_name; status: Status; via_part_ids: string[] }[];   // finisher-scoped
};
// GET /suppliers/{sid}/flag-preview?finisher_id=FIN-004
type FlagPreview = {
  before: Pick<ExposureSummary,'counts'|'units_per_year'|'revenue_per_year'>;
  after:  Pick<ExposureSummary,'counts'|'units_per_year'|'revenue_per_year'>;
  newly_affected: { toy_id; toy_name; status: Status; units_per_year; revenue_per_year }[];
  other_finishers_affected?: number;   // COULD
};
// POST /suppliers/{sid}/flag   {reason}  → 201 SupplierDetail-ish | 409 already flagged | 422
// POST /suppliers/{sid}/clear  {note}    → 200 | 409 not flagged | 422
// GET  /suppliers/{sid}/flags  → { action:'FLAG'|'CLEAR'; text; at; }[]   (newest first)
// GET  /data-quality → { issues: {code; severity:'warning'|'info'; title; explanation; count; rows: object[]}[] }
```
Assumption for the reconciler: **a flag is global per supplier** (child labour at a supplier is a fact about that supplier, not about one customer); impact numbers are finisher-scoped. The dialog says so explicitly. If backend instead makes flags finisher-scoped, only that one sentence of copy changes.

---

## 4. Components, state, queries

### 4.1 File layout
```
web/src/
  api/client.ts        fetch wrapper, ApiError
  api/types.ts         types from §3
  api/queries.ts       query-key factory + useXxx hooks + mutations
  lib/format.ts        fmtUnits, fmtUSD, fmtUSDCompact, fmtDate
  components/          StatusBadge, FlagBadge, DataTable, FilterChips, SearchInput,
                       FinisherSelect, AppShell, QueryState, ConfirmDialog, Toast
  features/dashboard/  DashboardPage, StatusCard, FlaggedSuppliersTable
  features/toys/       ToysPage, ToyDetailPage, TraceTree, BomLineNode, SourceRow
  features/suppliers/  SuppliersPage, SupplierDetailPage, FlagPanel, FlagDialog,
                       ClearDialog, ImpactPreview, FlagHistory
  features/dq/         DataQualityPage
  styles/tokens.css
  test/                server.ts (MSW), handlers.ts, fixtures.ts, render.tsx
```

### 4.2 Query keys (factory in `queries.ts`)
```ts
export const qk = {
  finishers:        ['finishers'] as const,
  summary:   (f) => ['finisher', f, 'summary'] as const,
  toys:      (f) => ['finisher', f, 'toys'] as const,
  toy:   (f, t) => ['finisher', f, 'toy', t] as const,
  suppliers: (f) => ['suppliers', { f }] as const,
  supplier:(s, f) => ['supplier', s, { f }] as const,
  preview: (s, f) => ['supplier', s, 'preview', { f }] as const,
  history:   (s) => ['supplier', s, 'history'] as const,
  dq:               ['data-quality'] as const,
};
```
Defaults: `staleTime: 30_000`, `retry: 1`, `refetchOnWindowFocus: false`. `finishers` and `dq`: `staleTime: Infinity` (static data). `preview`: `staleTime: 0`, `gcTime: 0`, `enabled: dialogOpen` (always fresh, never shown stale).

### 4.3 Mutations and cache invalidation
`useFlagSupplier()` / `useClearSupplier()`: **not optimistic.**
Reason: exposure is computed server-side over the BOM, the client can't reproduce it cheaply, and showing a wrong "Clear" for a toy in a child-labour context is worse than a 200 ms spinner. The action is rare and deliberate.

`onSuccess` invalidates (flags are global, so all finishers' views are stale):
```ts
qc.invalidateQueries({ queryKey: ['finisher'] });   // every summary, toys list, toy detail
qc.invalidateQueries({ queryKey: ['suppliers'] });  // lists (flag column, counts)
qc.invalidateQueries({ queryKey: ['supplier'] });   // details, history, preview
```
Active queries (the supplier page in view) refetch immediately; others refetch on next mount. `dq` and `finishers` are untouched. Also `onSuccess` with returned body: `setQueryData(qk.supplier(s,f), body)` if the backend returns the updated supplier detail, to avoid a flash.

### 4.4 Component inventory

| Component | Props | Owns state | Data | Tier |
|---|---|---|---|---|
| `AppShell` | children | — | `useFinishers()` | MUST |
| `FinisherSelect` | `value`, `onChange` | — (URL is the state) | finishers | MUST |
| `useFinisherId()` hook | — | reads `:finisherId` from `useParams`; writes last-used to `localStorage` | — | MUST |
| `QueryState` | `query`, `empty?`, `children(data)` | — | renders loading skeleton / error with Retry / empty / data | MUST |
| `StatusBadge` | `status: Status`, `size?` | — | — | MUST |
| `FlagBadge` | `flagged: boolean` | — | — | MUST |
| `DataTable<T>` | `rows`, `columns: {key, header, render?, sortValue?, align?}[]`, `rowKey`, `initialSort`, `searchKeys`, `emptyText` | sort + search (synced to URL via `useSearchParams`) | — | MUST (sort, search); SHOULD (URL sync) |
| `FilterChips` | `options: {value,label,count,icon}[]`, `value`, `onChange` | — | — | MUST |
| `DashboardPage` | — | — | `summary` | MUST |
| `StatusCard` | `status`, `count`, `units`, `revenue`, `to` | — | — | MUST |
| `ToysPage` | — | status/q/sort in URL | `toys` | MUST |
| `ToyDetailPage` | — | — | `toy` | MUST |
| `TraceTree` | `bom: BomLine[]` | `showClean: boolean` (default false) | — | MUST |
| `BomLineNode` | `line: BomLine`, `finisherId` | — | — | MUST |
| `SourceRow` | `source: Source`, `finisherId` | — | — | MUST |
| `SuppliersPage` | — | filter/q/sort in URL | `suppliers` | MUST |
| `SupplierDetailPage` | — | `dialog: 'flag'|'clear'|null` | `supplier` | MUST |
| `FlagPanel` | `supplier`, `onFlag`, `onClear` | — | — | MUST |
| `FlagDialog` | `supplier`, `finisherId`, `open`, `onClose` | `reason`, `touched`, `showToys` | `preview` (enabled when open), `useFlagSupplier` | MUST |
| `ImpactPreview` | `preview: FlagPreview`, `supplierName` | — | — | MUST |
| `ClearDialog` | `supplier`, `open`, `onClose` | `note` | `useClearSupplier` | MUST |
| `FlagHistory` | `supplierId` | — | `history` | SHOULD |
| `Toast` | via tiny context `useToast()` | queue | — | SHOULD (fallback: inline success banner on panel = MUST) |
| `DataQualityPage` | — | expanded sections | `dq` | SHOULD |

### 4.5 Loading / empty / error (every query goes through `QueryState`)
- **Loading:** grey skeleton rows (5) for tables, skeleton cards for dashboard. No full-page spinners. `aria-busy="true"` on the region.
- **Error:** inline box "Couldn't load toys. <detail>" + [Try again] (calls `refetch`). Network down → "Can't reach the FairToy API at localhost:8000. Is the backend running?"
- **404** from API on detail routes → "Toy TOY-9999 isn't in Arbor & Finch's catalogue." + back link (this also catches a shared toy opened under the wrong finisher).
- **Empty:** specific copy per screen (listed in §2 and §6), never a bare empty table.

---

## 5. Visual language

### 5.1 Status tokens (colour + icon + text, never colour alone)
| Status | Icon | Text | Colour token (light) | Shape cue |
|---|---|---|---|---|
| CONFIRMED | ✖ (inline SVG, `aria-hidden`) | "Confirmed" | `--status-confirmed: #B42318` on `#FEE4E2` | solid rail / filled badge |
| POSSIBLE | ◐ half-filled circle | "Possible" | `--status-possible: #B54708` on `#FEF0C7` | dashed rail / outlined badge |
| CLEAR | ✓ | "Clear" | `--status-clear: #067647` on `#DCFAE6` | no rail / subtle badge |
| Supplier flagged | ⚑ flag | "Flagged" | `--flag: #B42318` | — |
| Data warning | ⚠ | text | `--warn: #B54708` | — |

Red/amber/green is the convention users expect, but the differentiators that survive deuteranopia/greyscale are: **icon shape, badge fill (filled vs outlined), rail style (solid vs dashed), and the word**. All text/background pairs ≥ 4.5:1. Badge text is always rendered (not tooltip-only).

### 5.2 Number formatting (`lib/format.ts`, `Intl.NumberFormat('en-US')`)
| Value | Table cell | Summary card |
|---|---|---|
| units/year | `1,906,062` | `40.6M units/yr` (compact, 1 dp) |
| price | `$21.56` | — |
| revenue/year | `$41.1M` (compact, 1 dp; full value in `title`) | `$1.60B revenue/yr` (3 sig. figs) |
| unit cost | `$6.10` (always 2 dp) | — |
| quantity | `× 8 per toy` | — |
| dates | `26 Oct 2026, 14:32` (local time; ISO in `<time dateTime>`) | — |
Numeric columns right-aligned with `font-variant-numeric: tabular-nums`. Revenue = units_per_year × retail_price (computed by backend; label it "revenue/yr (est.)" in a footnote: "Units per year × retail price").

### 5.3 Tables
- Sort: click header button (`<button>` inside `<th>`), `aria-sort="ascending|descending|none"`, ⇅ / ▲ / ▼ glyph.
- Search: single input, case-insensitive substring over name + id (+ country for suppliers), 150 ms debounce not needed at this size.
- Filter: chip group with counts; implemented as `role="radiogroup"` of buttons with `aria-pressed`.
- Sticky header; no pagination (≤ 50 rows).

### 5.4 Accessibility
- All interactive elements reachable by Tab, visible `:focus-visible` outline (2px, `--focus: #1D4ED8`).
- Dialog: native `<dialog>` + `showModal()`, `aria-labelledby` (title), `aria-describedby` (impact summary). Initial focus on the reason textarea. `Esc` = Cancel (blocked while submitting). Focus returns to the trigger button on close.
- Textarea has visible `<label>`; error linked via `aria-describedby` and `aria-invalid`.
- Toast/success uses `role="status"` (polite); errors `role="alert"`.
- Trace tree: `<ul>`/`<li>` nested lists with headings; the "Show other parts" toggle is a `<button aria-expanded aria-controls>`. (Full `role="tree"` keyboard model = COULD, not worth the time.)
- Page `<title>` per route: "Marble Rover · Arbor & Finch · FairToy".
- Layout min width 1024 px is acceptable (desktop tool); no mobile layout (deliberately out).

---

## 6. Copy (exact strings)

**Glossary tooltips** (shown as ⓘ next to every status filter and on the dashboard):
- **Confirmed** — "This toy contains a part that only comes from a flagged supplier. Retailers will halt orders until it is recalled."
- **Possible** — "This toy uses a part made by a flagged supplier *and* by another supplier. Our data can't tell which one supplied your units. Check your purchase records."
- **Clear** — "No part in this toy comes from a flagged supplier."
- **Dual-sourced** — "This part is made by two suppliers."
- **Shared toy id** — "Another finisher sells a toy with this id. Both use the same bill of materials."

**Navigation / headings:** "Overview", "Toys", "Suppliers", "Data quality"; "Exposure overview — {finisher}"; "Why is this toy affected?"; "All other parts ({n})"; "Your toys using this supplier ({n})"; "Flag status"; "History".

**Buttons:** "Flag for child labour…" · "Flag {supplier}" · "Clear flag…" · "Clear flag" · "Cancel" · "View affected toys" · "Try again" · "Clear filters".

**Flag dialog (final wording):**
> **Flag {Supplier name} for child labour?**
> If you flag this supplier, {Finisher} will have:
> ✖ **{n} toys Confirmed** · {units} units/yr · {revenue} revenue/yr
> These toys contain a part that only {Supplier} supplies. Retailers will halt all {Finisher} orders until they are recalled.
> ◐ **{m} toys Possible** · {units} units/yr · {revenue} revenue/yr
> These toys use a part that {Supplier} and another supplier both make. We can't tell which one went into your toys. Check your sourcing records.
> Change vs now: +{Δconfirmed} Confirmed, +{Δpossible} Possible
> **Reason** (required, shown in history) — placeholder "e.g. Audit report AR-2026-114, Ningbo plant"
> This flag applies to {Supplier} for every finisher on FairToy.
> [Cancel] [⚑ Flag {Supplier}]

- Pluralisation: "1 toy" / "n toys"; Possible block hidden when m = 0; Confirmed block hidden when n = 0.
- Success: "{Supplier} flagged. {n} toys confirmed, {m} possible."
- Clear success: "Flag on {Supplier} cleared. Exposure recalculated."
- Validation: "Add a reason so others know why this supplier was flagged." / "Add a note explaining why the flag is cleared."

**Empty states:**
- Dashboard, no flags: "No suppliers are flagged. All {n} of {Finisher}'s toys are clear."
- Toys filter Confirmed, none: "No confirmed toys. Nothing is blocking retailer orders."
- Supplier with no toys for this finisher: "{Finisher} doesn't use {Supplier} in any toy."
- Sunrise Group: "This supplier has no factories or parts on record."
- History: "Never flagged."

---

## 7. Testing (Vitest + RTL + MSW)

Setup (SHOULD, ~15 min): `vitest` with `jsdom`, `@testing-library/jest-dom`, MSW `setupServer(...handlers)` in `test/setup.ts`; `renderWithProviders(ui, {route})` wraps a fresh `QueryClient({defaultOptions:{queries:{retry:false}}})` + `MemoryRouter`. Fixtures use the real ids from §1 (FIN-004, SUP-011, TOY-0220, TOY-0092, PRT-0028, FAC-0051/FAC-0185). jsdom lacks `HTMLDialogElement.showModal` → polyfill in setup (`HTMLDialogElement.prototype.showModal = function(){ this.open = true }`).

| # | Test | Asserts | Tier |
|---|---|---|---|
| T1 | `StatusBadge` renders each status | text "Confirmed/Possible/Clear" present; icon is `aria-hidden` | MUST |
| T2 | `TraceTree` with TOY-0220 fixture | affected section lists PRT-0039, PRT-0060 as Confirmed and PRT-0269 as "Possible · 1 of 2 sources flagged"; clean parts hidden until "Show" clicked; Confirmed lines appear before Possible | MUST |
| T3 | `TraceTree` with TOY-0092 (dual-sourced PRT-0028) | both sources rendered; Kalpa Works row says "flagged", Anhui Manufacturing row says "not flagged" | MUST |
| T4 | `FlagDialog` happy path | preview numbers render ("19 toys Confirmed", "3 toys Possible"); submit disabled with empty reason; type reason → enabled; click → MSW receives POST body `{reason}`; dialog closes; success text shown | MUST |
| T5 | Flag → invalidation | after flag on `SupplierDetailPage`, MSW toys handler switched to "flagged" fixture; navigating to toys list shows TOY-0220 as Confirmed without reload (proves `['finisher']` invalidation) | SHOULD |
| T6 | `FlagDialog` preview error | MSW returns 500 for preview → "impact will be calculated after" text, flag button still usable | SHOULD |
| T7 | Flag 409 | shows "already flagged" message, refetches supplier | COULD |
| T8 | Finisher in URL | render at `/f/FIN-004/toys`; select "Vega Playthings" → location is `/f/FIN-008/toys` and list refetched for FIN-008 | SHOULD |
| T9 | `ToysPage` filter + sort | click "Possible" chip → only Possible rows; URL has `status=possible`; header click toggles `aria-sort` | SHOULD |
| T10 | `QueryState` | loading → skeleton `aria-busy`; error → "Try again" triggers refetch | COULD |
| T11 | `format.ts` unit tests | `fmtUSDCompact(1.603e9) === '$1.60B'`, `fmtUnits(1906062) === '1,906,062'` | MUST (2 min) |

Not tested: visual styling, e2e (Playwright = next step).

---

## 8. Scope for ~1.25 h

### MUST (≈ 60–70 min)
1. Vite scaffold, Router, QueryClient, `api/client.ts`, types, query hooks, `format.ts`, `tokens.css` (10 min)
2. AppShell + FinisherSelect with finisher in path (5 min)
3. Dashboard: 3 status cards + flagged suppliers table (10 min)
4. Toys list: status chips + search + sort (DataTable) (10 min)
5. Toy detail: header + TraceTree (affected first, clean collapsed), Confirmed solid / Possible dashed (15 min)
6. Suppliers list + Supplier detail (factories, parts, toys, flag panel) (10 min)
7. FlagDialog with preview + required reason; ClearDialog with required note; invalidation (10 min)
8. Loading/error/empty via `QueryState`; T1–T4, T11 (10 min)

### SHOULD (≈ 15–20 min, in this order)
Flag history list · Data quality page · URL-synced sort/search · Toasts · shared-toy ⧉ marker · unit cost per source · T5, T6, T8, T9.

### COULD (stretch)
Graph view of the trace · "copy trace as text" for emailing a retailer · CSV export of affected toys · preview for clear · `other_finishers_affected` in dialog · dark mode · full ARIA tree keyboard model · "what-if" multi-supplier scenario (flag several in a sandbox before committing).

### Deliberately left out (and why)
- **Auth / user identity on flags** — out of scope per brief; history shows actions without "by whom" (field reserved).
- **Editing master data (CRUD for suppliers/parts/toys/BOM)** — the brief says finishers "input" data, but CSV ingestion covers it; forms for 6 entities would eat the whole budget and aren't assessed.
- **Optimistic updates** — correctness over 200 ms; explained in §4.3.
- **Pagination / virtualisation** — ≤ 50 rows per table.
- **Mobile layout, i18n, dark mode** — desktop compliance tool, English only.
- **Resolving Possible → Confirmed/Clear per toy** (e.g. "we buy PRT-0028 only from Anhui") — the right fix for dual sourcing, but needs a new data concept (finisher-level source pinning); listed as next step.
- **Charts** — numbers suffice for decisions; avoids a chart dependency.

### Next steps
1. Source pinning: let a finisher declare which source of a dual-sourced part they actually buy, turning Possible into Confirmed or Clear.
2. Recall workflow: mark a Confirmed toy "recalled", so the dashboard shows "orders blocked until N recalls done".
3. Retailer-facing export: PDF/CSV of the trace for each affected toy.
4. Who-did-what on flags once auth exists; require second approver for flagging (high-impact action).
5. Playwright e2e of the primary flow against the real API with seeded DB.
6. Graph view of supplier → factory → part → toy for a supplier-centric picture.
