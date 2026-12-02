import { useQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import {
  createColumnHelper,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
  type Updater,
} from '@tanstack/react-table'
import { Copy, Search, X } from 'lucide-react'
import { useMemo } from 'react'
import { suppliersQuery, toysQuery } from '@/api/queries'
import type { ToyRow } from '@/api/types'
import { clampPage, PAGE_SIZE, Pager } from '@/components/Pager'
import { PageHeader } from '@/components/PageHeader'
import { QueryState } from '@/components/QueryState'
import { formatSort, parseSort, SortableTable } from '@/components/SortableTable'
import { RANK, STATUS, StatusBadge } from '@/components/status'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { fmtUSD, fmtUSDCompact, fmtUnits } from '@/lib/format'

const route = getRouteApi('/f/$finisherId/toys')
const col = createColumnHelper<ToyRow>()
const FILTERS = ['all', 'affected', 'confirmed', 'possible', 'clear'] as const

export function ToysPage() {
  const { finisherId } = route.useParams()
  const toys = useQuery(toysQuery(finisherId))
  return <QueryState query={toys}>{(rows) => <ToysTable rows={rows} finisherId={finisherId} />}</QueryState>
}

function ToysTable({ rows, finisherId }: { rows: ToyRow[]; finisherId: string }) {
  const search = route.useSearch()
  const navigate = route.useNavigate()
  const suppliers = useQuery(suppliersQuery(finisherId))
  const supplierName = useMemo(
    () => new Map(suppliers.data?.map((s) => [s.supplier_id, s.supplier_name])),
    [suppliers.data],
  )

  // Counts follow the supplier filter, so "View affected toys" shows numbers that match the table.
  const scoped = useMemo(
    () => (search.supplier ? rows.filter((r) => r.flagged_supplier_ids.includes(search.supplier!)) : rows),
    [rows, search.supplier],
  )
  const counts = useMemo(() => {
    const c = { all: scoped.length, affected: 0, confirmed: 0, possible: 0, clear: 0 }
    for (const r of scoped) {
      c[r.status.toLowerCase() as 'clear']++
      if (r.status !== 'CLEAR') c.affected++
    }
    return c
  }, [scoped])

  const visible = useMemo(() => {
    const q = search.q?.trim().toLowerCase()
    return scoped.filter(
      (r) =>
        (!search.status ||
          (search.status === 'affected' ? r.status !== 'CLEAR' : r.status.toLowerCase() === search.status)) &&
        (!q || r.toy_name.toLowerCase().includes(q) || r.toy_id.toLowerCase().includes(q)),
    )
  }, [scoped, search.status, search.q])

  const columns = useMemo(
    () => [
      col.accessor('status', {
        header: 'Status',
        sortingFn: (a, b, id) => RANK[a.getValue<ToyRow['status']>(id)] - RANK[b.getValue<ToyRow['status']>(id)],
        sortDescFirst: true,
        cell: (c) => <StatusBadge status={c.getValue()} />,
      }),
      col.accessor('toy_name', {
        header: 'Toy',
        cell: ({ row: { original: t } }) => (
          <div className="flex items-center gap-2">
            <Link
              to="/f/$finisherId/toys/$toyId"
              params={{ finisherId, toyId: t.toy_id }}
              className="font-medium hover:underline"
            >
              {t.toy_name}
            </Link>
            <span className="font-mono text-xs text-muted-foreground">{t.toy_id}</span>
            {t.shared_with_finisher_ids.length > 0 && (
              <Tooltip>
                <TooltipTrigger asChild>
                  <Copy className="size-3.5 text-muted-foreground" aria-label="Shared toy id" />
                </TooltipTrigger>
                <TooltipContent>Another finisher sells a toy with this id. Both use the same bill of materials.</TooltipContent>
              </Tooltip>
            )}
          </div>
        ),
      }),
      col.accessor('units_per_year', { header: 'Units per year', meta: { align: 'right' }, cell: (c) => fmtUnits(c.getValue()) }),
      col.accessor('retail_price_cents', { header: 'Price', meta: { align: 'right' }, cell: (c) => fmtUSD(c.getValue()) }),
      col.accessor('annual_revenue_cents', {
        header: 'Revenue per year',
        meta: { align: 'right' },
        cell: (c) => fmtUSDCompact(c.getValue()),
      }),
      col.display({
        id: 'via',
        header: 'Flagged via',
        cell: ({ row: { original: t } }) =>
          t.flagged_supplier_ids.length ? (
            <span>
              {t.flagged_supplier_ids.map((id) => supplierName.get(id) ?? id).join(', ')}
              <span className="ml-1.5 text-xs text-muted-foreground">
                {t.affected_part_count} of {t.part_count} parts
              </span>
            </span>
          ) : (
            <span className="text-muted-foreground">None</span>
          ),
      }),
    ],
    [finisherId, supplierName],
  )

  const sorting = parseSort(search.sort)
  const page = clampPage(search.page, visible.length)
  const table = useReactTable({
    data: visible,
    columns,
    state: { sorting, pagination: { pageIndex: page - 1, pageSize: PAGE_SIZE } },
    onSortingChange: (u: Updater<SortingState>) => {
      const next = typeof u === 'function' ? u(sorting) : u
      setSearch({ sort: formatSort(next) })
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(), // sort the whole filtered list, then page it
    getPaginationRowModel: getPaginationRowModel(),
    getRowId: (r) => r.toy_id,
  })

  // Any filter or sort change starts again at page 1.
  const setSearch = (patch: Partial<typeof search>) =>
    navigate({ search: (s) => ({ ...s, page: undefined, ...patch }), replace: true })

  return (
    <section>
      <PageHeader
        title="Toys"
        description="Status is recalculated from the current supplier flags. Open a toy to trace it to its parts and suppliers."
      />
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
        <ToggleGroup
          type="single"
          variant="outline"
          size="sm"
          aria-label="Filter by status"
          value={search.status ?? 'all'}
          onValueChange={(v) => setSearch({ status: !v || v === 'all' ? undefined : (v as 'affected') })}
        >
          {FILTERS.map((f) => {
            const meta = f === 'all' || f === 'affected' ? null : STATUS[f.toUpperCase() as 'CLEAR']
            return (
              <ToggleGroupItem key={f} value={f} className="gap-1.5 px-3 capitalize">
                {meta && <meta.icon className={`size-3.5 ${meta.text}`} aria-hidden />}
                {f} <span className="text-muted-foreground tabular-nums">{counts[f]}</span>
              </ToggleGroupItem>
            )
          })}
        </ToggleGroup>
        {search.supplier && (
          <Button variant="secondary" size="sm" onClick={() => setSearch({ supplier: undefined })} aria-label="Remove supplier filter">
            Flagged via {supplierName.get(search.supplier) ?? search.supplier}
            <X aria-hidden />
          </Button>
        )}
        </div>
        <div className="relative w-full sm:w-64">
          <Search className="absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
          <Input
            aria-label="Search toys"
            placeholder="Search name or id…"
            className="pl-8"
            value={search.q ?? ''}
            onChange={(e) => setSearch({ q: e.target.value || undefined })}
          />
        </div>
      </div>

      <SortableTable
        table={table}
        empty={
          search.status === 'confirmed' && !search.q
            ? 'No confirmed toys. Nothing is blocking retailer orders.'
            : 'No toys match these filters. Clear the search or pick another status.'
        }
      />
      <Pager page={page} total={visible.length} noun="toys" onPage={(p) => setSearch({ page: p })} />
    </section>
  )
}
