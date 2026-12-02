import { flexRender, type Table as TanTable } from '@tanstack/react-table'
import { ArrowDown, ArrowUp, ChevronsUpDown } from 'lucide-react'
import type { ReactNode } from 'react'
import { DataFrame } from '@/components/DataFrame'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'

/** shadcn Table rendering a TanStack Table instance, with aria-sort on sortable headers. */
export function SortableTable<T>({ table, empty }: { table: TanTable<T>; empty: ReactNode }) {
  const rows = table.getRowModel().rows
  const align = (meta?: { align?: 'right' }) => (meta?.align === 'right' ? 'text-right' : undefined)
  return (
    <DataFrame>
      <Table>
        <TableHeader>
          {table.getHeaderGroups().map((hg) => (
            <TableRow key={hg.id} className="hover:bg-transparent">
              {hg.headers.map((h) => {
                const sorted = h.column.getIsSorted()
                const Icon = sorted === 'asc' ? ArrowUp : sorted === 'desc' ? ArrowDown : ChevronsUpDown
                return (
                  <TableHead
                    key={h.id}
                    aria-sort={sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : undefined}
                    className={cn('first:pl-4 last:pr-4', align(h.column.columnDef.meta))}
                  >
                    {h.column.getCanSort() ? (
                      <button
                        type="button"
                        onClick={h.column.getToggleSortingHandler()}
                        className={cn('inline-flex items-center gap-1 hover:text-foreground', sorted && 'text-foreground')}
                      >
                        {flexRender(h.column.columnDef.header, h.getContext())}
                        <Icon className={cn('size-3.5', !sorted && 'opacity-40')} aria-hidden />
                      </button>
                    ) : (
                      flexRender(h.column.columnDef.header, h.getContext())
                    )}
                  </TableHead>
                )
              })}
            </TableRow>
          ))}
        </TableHeader>
        <TableBody>
          {rows.length ? (
            rows.map((r) => (
              <TableRow key={r.id}>
                {r.getVisibleCells().map((c) => (
                  <TableCell
                    key={c.id}
                    className={cn('py-3 first:pl-4 last:pr-4', align(c.column.columnDef.meta), c.column.columnDef.meta?.align && 'tabular-nums')}
                  >
                    {flexRender(c.column.columnDef.cell, c.getContext())}
                  </TableCell>
                ))}
              </TableRow>
            ))
          ) : (
            <TableRow className="hover:bg-transparent">
              <TableCell colSpan={table.getAllLeafColumns().length} className="py-16 text-center text-muted-foreground">
                {empty}
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    </DataFrame>
  )
}

/** URL `sort=col` / `sort=-col` <-> TanStack SortingState. */
export const parseSort = (sort?: string) => (sort ? [{ id: sort.replace(/^-/, ''), desc: sort.startsWith('-') }] : [])
export const formatSort = (s: { id: string; desc: boolean }[]) => (s[0] ? (s[0].desc ? '-' : '') + s[0].id : undefined)

declare module '@tanstack/react-table' {
  interface ColumnMeta<TData, TValue> {
    align?: 'right'
    _?: [TData, TValue]
  }
}
