import { useQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import { ArrowRight, ChevronRight, CircleCheck, Lightbulb, OctagonX } from 'lucide-react'
import { Fragment, useState, type ReactNode } from 'react'
import { actionPlanQuery, finishersQuery, summaryQuery } from '@/api/queries'
import type { ActionPlan, ExposureSummary, PartSourcing } from '@/api/types'
import { DataFrame } from '@/components/DataFrame'
import { PageHeader } from '@/components/PageHeader'
import { clampPage, Pager } from '@/components/Pager'
import { QueryState } from '@/components/QueryState'
import { ShowMore } from '@/components/ShowMore'
import { RetailerNoticeDialog } from '@/components/RetailerNotice'
import { STATUS, StatusIcon } from '@/components/status'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { fmtUSD, fmtUSDCompact, fmtUnits, plural } from '@/lib/format'
import { cn } from '@/lib/utils'

const route = getRouteApi('/f/$finisherId/')
const STEP_PAGE = 10

/**
 * The first-hour view after a flag. Retailers halt ALL of a finisher's orders until confirmed toys are
 * recalled, so the page answers, in order: what must we recall, what can we still clear, how do we keep producing.
 */
export function ResponsePlanPage() {
  const { finisherId } = route.useParams()
  const plan = useQuery(actionPlanQuery(finisherId))
  const summary = useQuery(summaryQuery(finisherId))
  const finishers = useQuery(finishersQuery)
  const name = finishers.data?.find((f) => f.finisher_id === finisherId)?.finisher_name ?? finisherId
  return (
    <>
      <PageHeader title="Response plan" description={`What ${name} has to decide now, based on the current supplier flags.`} />
      <QueryState query={plan}>
        {(p) => (
          <QueryState query={summary}>{(sm) => <Plan plan={p} summary={sm} name={name} finisherId={finisherId} />}</QueryState>
        )}
      </QueryState>
    </>
  )
}

function Plan({ plan, summary, name, finisherId }: { plan: ActionPlan; summary: ExposureSummary; name: string; finisherId: string }) {
  const possibleToys = summary.by_status.POSSIBLE.toys
  const flaggedNames = summary.flagged_suppliers
    .map((f) => `${f.supplier_name} (${f.flag.status === 'verified' ? 'verified' : 'reported, unverified'})`)
    .join(', ')
  const mostOfCatalogue = plan.recall.length * 2 > plan.toy_count

  if (summary.flagged_supplier_count === 0 || plan.resource.length === 0) {
    return (
      <Situation tone="CLEAR">
        <h2 className="text-lg font-semibold">
          {summary.flagged_supplier_count === 0
            ? `No suppliers are flagged. All ${summary.toy_count} of ${name}'s toys are clear.`
            : `None of ${name}'s toys use the flagged suppliers.`}
        </h2>
        <p className="mt-1 max-w-[65ch] text-sm text-muted-foreground">
          When a supplier is flagged, this page lists the toys to recall, the purchase records to check and the parts
          that need a new source.
        </p>
        <Button asChild variant="outline" className="mt-4">
          <Link to="/f/$finisherId/suppliers" params={{ finisherId }}>
            Review suppliers
          </Link>
        </Button>
      </Situation>
    )
  }

  const switchable = plan.resource.filter((p) => p.clean_sources.length).length
  return (
    <div className="space-y-10">
      <Situation tone={plan.orders_blocked ? 'CONFIRMED' : 'POSSIBLE'}>
        <h2 className="text-lg font-semibold text-balance">
          {plan.orders_blocked
            ? `Retailers will halt all ${name} orders until ${plural(plan.recall.length, 'confirmed toy')} are recalled.`
            : `No confirmed toys, so orders are not halted. ${plural(possibleToys, 'toy')} still need a purchase-record check.`}
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">Flagged: {flaggedNames}</p>
        {mostOfCatalogue && (
          <p className="mt-2 max-w-[65ch] text-sm">
            That is {plan.recall.length} of your {plan.toy_count} toys: most of the catalogue. Tell retailers as one
            notice, not toy by toy, and say which toys are on hold and which can be sold once the halt lifts.
          </p>
        )}
        <div className="mt-4">
          <RetailerNoticeDialog finisherId={finisherId} />
        </div>
        <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 border-t pt-4 md:grid-cols-4">
          <Stat label="To recall" value={plan.recall.length} className={STATUS.CONFIRMED.text} />
          <Stat label="To check" value={possibleToys} hint={plan.verify.length ? plural(plan.verify.length, 'part') : undefined} className={STATUS.POSSIBLE.text} />
          <Stat label="Carry on" value={plan.unaffected.toys} hint="clear toys" />
          <Stat
            label="Revenue in recalled toys"
            value={fmtUSDCompact(summary.by_status.CONFIRMED.annual_revenue_cents)}
            hint="per year"
          />
        </dl>
      </Situation>

      {plan.related_risks.length > 0 && (
        <section className="rounded-xl border border-l-4 border-l-status-possible bg-card p-5">
          <h2 className="font-semibold">Review related suppliers</h2>
          <p className="mt-1 max-w-[65ch] text-sm text-muted-foreground">
            These unflagged suppliers share a name with a flagged one, so they are probably the same company. You still
            buy from them. Check whether the evidence covers them too.
          </p>
          <ul className="mt-3 space-y-1.5 text-sm">
            {plan.related_risks.map((r) => (
              <li key={r.supplier_id} className="flex flex-wrap items-center gap-x-2">
                <Link
                  to="/f/$finisherId/suppliers/$supplierId"
                  params={{ finisherId, supplierId: r.supplier_id }}
                  className="font-medium hover:underline"
                >
                  {r.supplier_name}
                </Link>
                <span className="text-muted-foreground">
                  related to {r.related_to_supplier_names.join(' and ')}, used in{' '}
                  {plural(r.your_toys, 'of your toys', 'of your toys')}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <ol className="space-y-12">
        <Step
          n={1}
          title={plan.recall.length ? `Recall ${plural(plan.recall.length, 'confirmed toy')}` : 'Nothing to recall'}
          description="Every source of at least one part in these toys is flagged, so there is no doubt. Recalling them is what lifts the order halt."
          action={
            plan.recall.length > 0 && (
              <Button asChild variant="ghost" size="sm">
                <Link to="/f/$finisherId/toys" params={{ finisherId }} search={{ status: 'confirmed' }}>
                  Open in toys <ArrowRight aria-hidden />
                </Link>
              </Button>
            )
          }
        >
          {plan.recall.length > 0 && <RecallTable plan={plan} finisherId={finisherId} />}
        </Step>

        <Step
          n={2}
          title={plan.verify.length ? `Check purchase records for ${plural(plan.verify.length, 'part')}` : 'Nothing to check'}
          description={
            plan.verify.length
              ? `Each of these parts comes from a flagged supplier and a clean one, and the bill of materials doesn't say which went into your units. Checking ${plural(plan.verify.length, 'part')} settles ${plural(possibleToys, 'possible toy')}.`
              : 'No toy is only possibly affected.'
          }
        >
          {plan.verify.length > 0 && (
            <div className="grid gap-3">
              {plan.verify.map((p) => (
                <VerifyPart key={p.part_id} part={p} finisherId={finisherId} />
              ))}
            </div>
          )}
        </Step>

        <Step
          n={3}
          title={`Re-source ${plural(plan.resource.length, 'part')}`}
          description={resourceCopy(switchable, plan.resource.length - switchable)}
        >
          <ResourceTable parts={plan.resource} finisherId={finisherId} />
        </Step>
      </ol>
    </div>
  )
}

function resourceCopy(canSwitch: number, needNew: number): string {
  const sw = canSwitch ? `${plural(canSwitch, 'part')} can switch to a supplier that already makes the same part.` : ''
  const nw = needNew
    ? ` ${plural(needNew, 'part')} need a new supplier before production can restart. Each row suggests unflagged suppliers that make that type of part.`
    : ''
  return (sw + nw).trim()
}

function Situation({ tone, children }: { tone: keyof typeof STATUS; children: ReactNode }) {
  return <section className={cn('rounded-xl border border-l-4 bg-card p-5 md:p-6', STATUS[tone].rail)}>{children}</section>
}

function Stat({ label, value, hint, className }: { label: string; value: ReactNode; hint?: string; className?: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className={cn('mt-1 text-2xl font-semibold tabular-nums', className)}>
        {value}
        {hint && <span className="ml-1.5 text-sm font-normal text-muted-foreground">{hint}</span>}
      </dd>
    </div>
  )
}

function Step({ n, title, description, action, children }: {
  n: number
  title: string
  description: string
  action?: ReactNode
  children?: ReactNode
}) {
  return (
    <li className="grid grid-cols-[2rem_1fr] gap-x-4">
      <span
        aria-hidden
        className="flex size-8 items-center justify-center rounded-full border bg-card text-sm font-semibold tabular-nums"
      >
        {n}
      </span>
      <div className="min-w-0 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <h2 className="text-lg leading-8 font-semibold">{title}</h2>
            <p className="max-w-[65ch] text-sm text-muted-foreground">{description}</p>
          </div>
          {action}
        </div>
        {children}
      </div>
    </li>
  )
}

function RecallTable({ plan, finisherId }: { plan: ActionPlan; finisherId: string }) {
  const [requested, setPage] = useState(1)
  const page = clampPage(requested, plan.recall.length, STEP_PAGE) // the list can shrink after a refetch
  const rows = plan.recall.slice((page - 1) * STEP_PAGE, page * STEP_PAGE)
  return (
    <div className="space-y-3">
      <DataFrame>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Toy</TableHead>
              <TableHead className="text-right">Units per year</TableHead>
              <TableHead className="text-right">Revenue per year</TableHead>
              <TableHead className="pr-4 text-right">Affected parts</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((t) => (
              <TableRow key={t.toy_id}>
                <TableCell className="pl-4">
                  <Link to="/f/$finisherId/toys/$toyId" params={{ finisherId, toyId: t.toy_id }} className="font-medium hover:underline">
                    {t.toy_name}
                  </Link>
                  <span className="ml-2 font-mono text-xs text-muted-foreground">{t.toy_id}</span>
                </TableCell>
                <TableCell className="text-right tabular-nums">{fmtUnits(t.units_per_year)}</TableCell>
                <TableCell className="text-right tabular-nums">{fmtUSDCompact(t.annual_revenue_cents)}</TableCell>
                <TableCell className="pr-4 text-right tabular-nums text-muted-foreground">
                  {t.affected_part_count} of {t.part_count}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </DataFrame>
      <Pager page={page} total={plan.recall.length} pageSize={STEP_PAGE} noun="toys" onPage={setPage} />
    </div>
  )
}

function VerifyPart({ part, finisherId }: { part: PartSourcing; finisherId: string }) {
  const one = part.toys.length === 1
  const names = (xs: PartSourcing['clean_sources']) => xs.map((s) => `${s.supplier_name} (${s.factory_id})`).join(', ')
  return (
    <div className="rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-medium">
          {part.part_name} <span className="ml-1 font-mono text-xs text-muted-foreground">{part.part_id}</span>
        </p>
        <p className="text-sm text-muted-foreground">
          {plural(part.toys.length, 'toy')}, {fmtUSDCompact(part.annual_revenue_cents)} revenue per year
        </p>
      </div>
      <div className="mt-3 grid gap-2 text-sm md:grid-cols-2">
        <p className="flex gap-2 rounded-lg bg-status-clear/5 p-3">
          <CircleCheck className="mt-0.5 size-4 shrink-0 text-status-clear" aria-hidden />
          <span>
            Units from <strong>{names(part.clean_sources)}</strong>: {one ? 'this toy is' : 'these toys are'} clear.
          </span>
        </p>
        <p className="flex gap-2 rounded-lg bg-status-confirmed/5 p-3">
          <OctagonX className="mt-0.5 size-4 shrink-0 text-status-confirmed" aria-hidden />
          <span>
            Units from <strong>{names(part.flagged_sources)}</strong>: recall {one ? 'it' : 'them'} too.
          </span>
        </p>
      </div>
      <ShowMore items={part.toys} step={8}>
        {(shown) => (
          <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-sm">
            {shown.map((t) => (
              <li key={t.toy_id} className="flex items-center gap-1.5">
                <StatusIcon status={t.status} />
                <Link to="/f/$finisherId/toys/$toyId" params={{ finisherId, toyId: t.toy_id }} className="hover:underline">
                  {t.toy_name}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </ShowMore>
    </div>
  )
}

function ResourceTable({ parts, finisherId }: { parts: PartSourcing[]; finisherId: string }) {
  const [requested, setPage] = useState(1)
  const [open, setOpen] = useState<string | null>(null)
  const page = clampPage(requested, parts.length, STEP_PAGE) // the list can shrink after a refetch
  const rows = parts.slice((page - 1) * STEP_PAGE, page * STEP_PAGE)
  return (
    <div className="space-y-3">
      <DataFrame>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-4">Part</TableHead>
              <TableHead>Flagged source</TableHead>
              <TableHead className="text-right">Your toys</TableHead>
              <TableHead className="pr-4">Suggested next move</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((p) => {
              const expanded = open === p.part_id
              return (
                <Fragment key={p.part_id}>
                  <TableRow className={cn(expanded && 'border-b-0 bg-muted/30')}>
                    <TableCell className="pl-4 align-top">
                      {p.part_name}
                      <span className="ml-2 font-mono text-xs text-muted-foreground">{p.part_id}</span>
                    </TableCell>
                    <TableCell className="align-top">
                      {p.flagged_sources.map((s) => (
                        <span key={s.factory_id}>
                          <SupplierLink id={s.supplier_id} name={s.supplier_name} finisherId={finisherId} />{' '}
                          <span className="font-mono text-xs text-muted-foreground">{s.factory_id}</span>
                        </span>
                      ))}
                    </TableCell>
                    <TableCell className="text-right align-top tabular-nums">{p.toys.length}</TableCell>
                    <TableCell className="pr-4 align-top whitespace-normal">
                      <NextMove part={p} finisherId={finisherId} />
                      {p.alternatives.length > 0 && (
                        <Button
                          variant="link"
                          size="sm"
                          className="h-auto px-0 text-xs"
                          aria-expanded={expanded}
                          aria-controls={`alts-${p.part_id}`}
                          onClick={() => setOpen(expanded ? null : p.part_id)}
                        >
                          <ChevronRight className={cn('transition-transform', expanded && 'rotate-90')} aria-hidden />
                          {expanded ? 'Hide options' : `Compare ${plural(p.alternatives.length, 'option')}`}
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                  {expanded && (
                    <TableRow id={`alts-${p.part_id}`} className="bg-muted/30 hover:bg-muted/30">
                      <TableCell colSpan={4} className="px-4 pt-0 pb-4 whitespace-normal">
                        <Alternatives part={p} finisherId={finisherId} />
                      </TableCell>
                    </TableRow>
                  )}
                </Fragment>
              )
            })}
          </TableBody>
        </Table>
      </DataFrame>
      <Pager page={page} total={parts.length} pageSize={STEP_PAGE} noun="parts" onPage={setPage} />
    </div>
  )
}

function SupplierLink({ id, name, finisherId }: { id: string; name: string; finisherId: string }) {
  return (
    <Link to="/f/$finisherId/suppliers/$supplierId" params={{ finisherId, supplierId: id }} className="font-medium hover:underline">
      {name}
    </Link>
  )
}

/** One-line recommendation: switch to an existing source, else the best-ranked maker of the same type of part. */
function NextMove({ part, finisherId }: { part: PartSourcing; finisherId: string }) {
  const best = part.alternatives[0]
  if (!best) {
    return (
      <span className="flex items-center gap-1.5 text-muted-foreground">
        <OctagonX className="size-4 shrink-0 text-status-confirmed" aria-hidden />
        No other supplier on record makes this type of part
      </span>
    )
  }
  if (best.match === 'same_part') {
    return (
      <span className="flex items-center gap-1.5">
        <CircleCheck className="size-4 shrink-0 text-status-clear" aria-hidden />
        <span>
          Switch to <SupplierLink id={best.supplier_id} name={best.supplier_name} finisherId={finisherId} />, already a source
        </span>
      </span>
    )
  }
  return (
    <span className="flex items-center gap-1.5">
      <Lightbulb className="size-4 shrink-0 text-status-possible" aria-hidden />
      <span>
        Try <SupplierLink id={best.supplier_id} name={best.supplier_name} finisherId={finisherId} />
        <span className="text-muted-foreground">
          {best.your_toys > 0 ? ', already a supplier of yours' : ', a new supplier'}
        </span>
      </span>
    </span>
  )
}

function costDelta(cents: number, base: number): string {
  const d = cents - base
  if (d === 0) return 'same cost'
  return `${d > 0 ? '+' : '−'}${fmtUSD(Math.abs(d))}`
}

function Alternatives({ part, finisherId }: { part: PartSourcing; finisherId: string }) {
  const sameType = part.alternatives.some((a) => a.match === 'same_type')
  return (
    <div className="space-y-3 rounded-lg border bg-card p-3">
      {sameType && (
        <p className="text-xs text-muted-foreground">
          These suppliers make {part.part_name} parts under their own part numbers. Same type of part, not
          necessarily the same spec, so qualify it before switching. Ranked: suppliers you already buy from first,
          then closest unit cost to the flagged source ({fmtUSD(part.unit_cost_cents)}).
        </p>
      )}
      {part.excluded_related.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Left out as probable sister companies of a flagged supplier: {part.excluded_related.join(', ')}.
        </p>
      )}
      <ShowMore items={part.alternatives} step={5}>
        {(shown) => (
          <ul className="divide-y text-sm">
            {shown.map((a) => (
              <li key={a.supplier_id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
                <span className="min-w-48">
                  <SupplierLink id={a.supplier_id} name={a.supplier_name} finisherId={finisherId} />
                </span>
                <span className="text-muted-foreground">
                  {a.match === 'same_part' ? 'Same part' : <span className="font-mono text-xs">{a.part_id}</span>}
                  {' at '}
                  <span className="font-mono text-xs">{a.factory_id}</span>, {a.country}
                </span>
                <span className="ml-auto flex items-center gap-3">
                  {a.match === 'same_part' ? (
                    <Badge variant="outline" className="border-status-clear/40 text-status-clear">
                      No requalification
                    </Badge>
                  ) : a.your_toys > 0 ? (
                    <Badge variant="secondary">Supplies {plural(a.your_toys, 'of your toys', 'of your toys')}</Badge>
                  ) : (
                    <Badge variant="outline">New supplier</Badge>
                  )}
                  <span className="w-28 text-right tabular-nums">
                    {fmtUSD(a.unit_cost_cents)}{' '}
                    <span className="text-xs text-muted-foreground">{costDelta(a.unit_cost_cents, part.unit_cost_cents)}</span>
                  </span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </ShowMore>
    </div>
  )
}
