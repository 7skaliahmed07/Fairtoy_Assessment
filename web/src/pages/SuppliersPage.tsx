import { useQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import {
  createColumnHelper,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
} from '@tanstack/react-table'
import { Flag, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { suppliersQuery } from '@/api/queries'
import type { SupplierRow } from '@/api/types'
import { clampPage, PAGE_SIZE, Pager } from '@/components/Pager'
import { PageHeader } from '@/components/PageHeader'
import { QueryState } from '@/components/QueryState'
import { SortableTable } from '@/components/SortableTable'
import { Input } from '@/components/ui/input'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'

const route = getRouteApi('/f/$finisherId/suppliers')
const col = createColumnHelper<SupplierRow>()

export function SuppliersPage() {
  const { finisherId } = route.useParams()
  const suppliers = useQuery(suppliersQuery(finisherId))
  return <QueryState query={suppliers}>{(rows) => <SuppliersTable rows={rows} finisherId={finisherId} />}</QueryState>
}

function SuppliersTable({ rows, finisherId }: { rows: SupplierRow[]; finisherId: string }) {
  const search = route.useSearch()
  const navigate = route.useNavigate()
  // Most consequential first: flagged, then most of your toys.
  const [sorting, setSorting] = useState<SortingState>([
    { id: 'flag', desc: true },
    { id: 'finisher_toy_count', desc: true },
  ])
  const flaggedCount = rows.filter((r) => r.active_flag).length

  const visible = useMemo(() => {
    const q = search.q?.trim().toLowerCase()
    return rows.filter(
      (r) =>
        (!search.flag || (search.flag === 'flagged') === Boolean(r.active_flag)) &&
        (!q || [r.supplier_name, r.supplier_id, r.hq_country].some((v) => v.toLowerCase().includes(q))),
    )
  }, [rows, search.flag, search.q])

  const columns = useMemo(
    () => [
      col.accessor((r) => (r.active_flag ? (r.active_flag.status === 'verified' ? 2 : 1) : 0), {
        id: 'flag',
        header: 'Flag',
        sortDescFirst: true,
        cell: (c) =>
          c.getValue() ? (
            <span className="inline-flex items-center gap-1.5 font-medium text-status-confirmed">
              <Flag className="size-4" aria-hidden /> {c.getValue() === 2 ? 'Verified' : 'Reported'}
            </span>
          ) : (
            <span className="text-muted-foreground">Not flagged</span>
          ),
      }),
      col.accessor('supplier_name', {
        header: 'Supplier',
        cell: ({ row: { original: s } }) => (
          <Link
            to="/f/$finisherId/suppliers/$supplierId"
            params={{ finisherId, supplierId: s.supplier_id }}
            className="font-medium hover:underline"
          >
            {s.supplier_name}
          </Link>
        ),
      }),
      col.accessor('supplier_id', {
        header: 'Id',
        cell: (c) => <span className="font-mono text-xs text-muted-foreground">{c.getValue()}</span>,
      }),
      col.accessor('hq_country', { header: 'Headquarters' }),
      col.accessor((r) => r.related_supplier_ids.length, {
        id: 'related',
        header: 'Sister cos.',
        meta: { align: 'right' },
        cell: (c) => (c.getValue() ? c.getValue() : <span className="text-muted-foreground">0</span>),
      }),
      col.accessor('factory_count', { header: 'Factories', meta: { align: 'right' } }),
      col.accessor('part_count', { header: 'Parts', meta: { align: 'right' } }),
      col.accessor('finisher_toy_count', { header: 'Your toys', meta: { align: 'right' }, sortDescFirst: true }),
    ],
    [finisherId],
  )

  const page = clampPage(search.page, visible.length)
  const setSearch = (patch: Partial<typeof search>) =>
    navigate({ search: (s) => ({ ...s, page: undefined, ...patch }), replace: true })
  const table = useReactTable({
    data: visible,
    columns,
    state: { sorting, pagination: { pageIndex: page - 1, pageSize: PAGE_SIZE } },
    onSortingChange: (u) => {
      setSorting(u)
      setSearch({})
    },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    getRowId: (r) => r.supplier_id,
  })

  return (
    <section>
      <PageHeader
        title="Suppliers"
        description="Every supplier, with how many of your toys use one of its parts. Open a supplier to flag it."
      />
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <ToggleGroup
          type="single"
          variant="outline"
          size="sm"
          aria-label="Filter by flag"
          value={search.flag ?? 'all'}
          onValueChange={(v) => setSearch({ flag: !v || v === 'all' ? undefined : (v as 'flagged') })}
        >
          <ToggleGroupItem value="all" className="gap-1.5 px-3">
            All <span className="text-muted-foreground tabular-nums">{rows.length}</span>
          </ToggleGroupItem>
          <ToggleGroupItem value="flagged" className="gap-1.5 px-3">
            <Flag className="size-3.5 text-status-confirmed" aria-hidden /> Flagged{' '}
            <span className="text-muted-foreground tabular-nums">{flaggedCount}</span>
          </ToggleGroupItem>
          <ToggleGroupItem value="unflagged" className="gap-1.5 px-3">
            Not flagged <span className="text-muted-foreground tabular-nums">{rows.length - flaggedCount}</span>
          </ToggleGroupItem>
        </ToggleGroup>
        <div className="relative w-full sm:w-64">
          <Search className="absolute top-2.5 left-2.5 size-4 text-muted-foreground" aria-hidden />
          <Input
            aria-label="Search suppliers"
            placeholder="Search name, id, country…"
            className="pl-8"
            value={search.q ?? ''}
            onChange={(e) => setSearch({ q: e.target.value || undefined })}
          />
        </div>
      </div>
      <SortableTable table={table} empty="No suppliers match these filters." />
      <Pager page={page} total={visible.length} noun="suppliers" onPage={(p) => setSearch({ page: p })} />
    </section>
  )
}
