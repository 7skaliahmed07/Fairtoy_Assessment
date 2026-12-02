import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/components/ui/button'

export const PAGE_SIZE = 15

/** "Showing 16 to 30 of 42" with previous/next. `page` is 1-based. */
export function Pager({ page, total, pageSize = PAGE_SIZE, onPage, noun = 'rows' }: {
  page: number
  total: number
  pageSize?: number
  onPage: (page: number) => void
  noun?: string
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  if (total <= pageSize) return <p className="text-xs text-muted-foreground">Showing all {total} {noun}.</p>
  const from = (page - 1) * pageSize + 1
  const to = Math.min(page * pageSize, total)
  return (
    <nav className="flex items-center justify-between gap-3 text-sm" aria-label="Pagination">
      <p className="text-muted-foreground">
        Showing {from} to {to} of {total} {noun}
      </p>
      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          <ChevronLeft aria-hidden /> Previous
        </Button>
        <span className="tabular-nums text-muted-foreground" aria-current="page">
          Page {page} of {pages}
        </span>
        <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next <ChevronRight aria-hidden />
        </Button>
      </div>
    </nav>
  )
}

/** Clamp a requested page into range (e.g. after a filter shrinks the list). */
export const clampPage = (page: number | undefined, total: number, pageSize = PAGE_SIZE) =>
  Math.min(Math.max(1, page ?? 1), Math.max(1, Math.ceil(total / pageSize)))
