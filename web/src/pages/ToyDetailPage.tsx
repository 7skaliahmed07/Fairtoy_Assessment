import { useQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import { ChevronRight, Copy } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { finishersQuery, toyQuery } from '@/api/queries'
import type { ToyDetail } from '@/api/types'
import { PageHeader } from '@/components/PageHeader'
import { QueryState } from '@/components/QueryState'
import { STATUS, StatusBadge } from '@/components/status'
import { TraceTree } from '@/components/TraceTree'
import { Button } from '@/components/ui/button'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { fmtUSD, fmtUSDCompact, fmtUnits } from '@/lib/format'
import { cn } from '@/lib/utils'

const route = getRouteApi('/f/$finisherId/toys/$toyId')

export function ToyDetailPage() {
  const { finisherId, toyId } = route.useParams()
  const toy = useQuery(toyQuery(finisherId, toyId))
  return <QueryState query={toy}>{(t) => <ToyView toy={t} finisherId={finisherId} />}</QueryState>
}

function ToyView({ toy, finisherId }: { toy: ToyDetail; finisherId: string }) {
  const finishers = useQuery(finishersQuery)
  const affected = toy.bom.filter((l) => l.status !== 'CLEAR')
  const clean = toy.bom.filter((l) => l.status === 'CLEAR')
  const [open, setOpen] = useState(false)
  const S = STATUS[toy.status]
  const sharedWith = toy.shared_with_finisher_ids
    .map((id) => finishers.data?.find((f) => f.finisher_id === id)?.finisher_name ?? id)
    .join(', ')

  return (
    <>
      <PageHeader
        crumbs={[
          <Link key="toys" to="/f/$finisherId/toys" params={{ finisherId }}>
            Toys
          </Link>,
        ]}
        title={
          <>
            {toy.toy_name} <span className="ml-1 font-mono text-base font-normal text-muted-foreground">{toy.toy_id}</span>
          </>
        }
        actions={<StatusBadge status={toy.status} variant="pill" />}
      />

      <dl className="mb-6 grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border md:grid-cols-4">
        <Fact label="Retail price" value={fmtUSD(toy.retail_price_cents)} />
        <Fact label="Units per year" value={fmtUnits(toy.units_per_year)} />
        <Fact label="Revenue per year" value={fmtUSDCompact(toy.annual_revenue_cents)} />
        <Fact label="Parts in bill of materials" value={toy.part_count} />
      </dl>

      {(toy.status !== 'CLEAR' || sharedWith) && (
        <div className="mb-8 space-y-2 text-sm">
          {toy.status !== 'CLEAR' && (
            <p className={cn('border-l-4 pl-3', S.rail)}>{S.help}</p>
          )}
          {sharedWith && (
            <p className="flex items-center gap-2 text-muted-foreground">
              <Copy className="size-4 shrink-0" aria-hidden />
              Also sold by {sharedWith} under the same toy id, with the same bill of materials.
            </p>
          )}
        </div>
      )}

      {affected.length > 0 ? (
        <section className="space-y-4">
          <SectionTitle hint={`${affected.length} of ${toy.part_count} parts`}>Why this toy is affected</SectionTitle>
          <TraceTree lines={affected} finisherId={finisherId} />
          <Collapsible open={open} onOpenChange={setOpen}>
            <CollapsibleTrigger asChild>
              <Button variant="ghost" size="sm" className="-ml-2 text-muted-foreground">
                <ChevronRight className={cn('transition-transform', open && 'rotate-90')} aria-hidden />
                {open ? 'Hide' : 'Show'} the {clean.length} parts that are not affected
              </Button>
            </CollapsibleTrigger>
            <CollapsibleContent className="pt-3">
              <TraceTree lines={clean} finisherId={finisherId} />
            </CollapsibleContent>
          </Collapsible>
        </section>
      ) : (
        // Nothing affected: show the toy, part and supplier relation without a click.
        <section className="space-y-4">
          <SectionTitle hint={`${toy.part_count} parts`}>Bill of materials</SectionTitle>
          <TraceTree lines={clean} finisherId={finisherId} />
        </section>
      )}
    </>
  )
}

function Fact({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="bg-card p-4">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-xl font-semibold tabular-nums">{value}</dd>
    </div>
  )
}

function SectionTitle({ children, hint }: { children: ReactNode; hint?: string }) {
  return (
    <h2 className="flex items-baseline gap-2 text-lg font-semibold">
      {children}
      {hint && <span className="text-sm font-normal text-muted-foreground">{hint}</span>}
    </h2>
  )
}
