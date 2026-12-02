import { useQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import { ArrowRight, Flag, TriangleAlert } from 'lucide-react'
import { useRef, type ReactNode } from 'react'
import { finishersQuery, summaryQuery, supplierQuery } from '@/api/queries'
import type { SupplierDetail } from '@/api/types'
import { DataFrame } from '@/components/DataFrame'
import { FlagDialog, FlagReview } from '@/components/FlagDialogs'
import { PageHeader } from '@/components/PageHeader'
import { QueryState } from '@/components/QueryState'
import { ShowMore } from '@/components/ShowMore'
import { STATUS, StatusBadge } from '@/components/status'
import { Badge } from '@/components/ui/badge'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { fmtDateTime, fmtUSD, plural } from '@/lib/format'
import { cn } from '@/lib/utils'

const route = getRouteApi('/f/$finisherId/suppliers/$supplierId')

export function SupplierDetailPage() {
  const { finisherId, supplierId } = route.useParams()
  const supplier = useQuery(supplierQuery(finisherId, supplierId))
  return <QueryState query={supplier}>{(s) => <SupplierView s={s} finisherId={finisherId} />}</QueryState>
}

function SupplierView({ s, finisherId }: { s: SupplierDetail; finisherId: string }) {
  const finishers = useQuery(finishersQuery)
  const summary = useQuery(summaryQuery(finisherId))
  const panelRef = useRef<HTMLHeadingElement>(null)
  const finisherName = finishers.data?.find((f) => f.finisher_id === finisherId)?.finisher_name ?? finisherId
  // Per-supplier counts come from the summary, never from tallying s.toys[].status (04 §6.2).
  const impact = summary.data?.flagged_suppliers.find((x) => x.supplier_id === s.supplier_id)
  const flag = s.active_flag
  const common = { supplierId: s.supplier_id, supplierName: s.supplier_name, finisherName, returnFocus: panelRef }
  const nameOf = (fid: string | null) => (fid && finishers.data?.find((f) => f.finisher_id === fid)?.finisher_name) || fid || 'an earlier user'

  return (
    <>
      <PageHeader
        crumbs={[
          <Link key="s" to="/f/$finisherId/suppliers" params={{ finisherId }}>
            Suppliers
          </Link>,
        ]}
        title={
          <>
            {s.supplier_name}{' '}
            <span className="ml-1 font-mono text-base font-normal text-muted-foreground">{s.supplier_id}</span>
          </>
        }
        description={`Headquarters in ${s.hq_country}. ${s.factory_count} factories, ${s.part_count} parts on record.`}
        actions={
          flag ? (
            <FlagReview {...common} finisherId={finisherId} flag={flag} nameOf={nameOf} />
          ) : (
            <FlagDialog {...common} finisherId={finisherId} usedByFinisher={s.finisher_toy_count} related={s.related} />
          )
        }
      />

      <section
        aria-labelledby="flag-status"
        className={cn('mb-8 rounded-xl border border-l-4 bg-card p-5', flag ? STATUS.CONFIRMED.rail : 'border-l-border')}
      >
        <h2 id="flag-status" ref={panelRef} tabIndex={-1} className="flex items-center gap-2 font-semibold outline-none">
          {flag ? (
            <>
              <Flag className="size-4 text-status-confirmed" aria-hidden />
              {flag.status === 'verified' ? 'Child labour: verified' : 'Child labour: reported, not yet verified'}
              <span className="text-sm font-normal text-muted-foreground">since {fmtDateTime(flag.flagged_at)}</span>
            </>
          ) : (
            'Not flagged'
          )}
        </h2>
        {flag ? (
          <div className="mt-3 space-y-3 text-sm">
            <dl className="grid max-w-3xl gap-x-6 gap-y-1 sm:grid-cols-[auto_1fr]">
              <dt className="text-muted-foreground">Reported by</dt>
              <dd>
                {nameOf(flag.flagged_by_finisher_id)}: “{flag.reason}”
              </dd>
              {flag.verified_by_finisher_id && (
                <>
                  <dt className="text-muted-foreground">Verified by</dt>
                  <dd>
                    {nameOf(flag.verified_by_finisher_id)}, {fmtDateTime(flag.verified_at!)}: “{flag.verification_note}”
                  </dd>
                </>
              )}
              {flag.clear_requested_by_finisher_id && (
                <>
                  <dt className="text-muted-foreground">Clearance</dt>
                  <dd>
                    Requested by {nameOf(flag.clear_requested_by_finisher_id)}: “{flag.clear_request_note}”. Needs a second
                    finisher to confirm.
                  </dd>
                </>
              )}
              <dt className="text-muted-foreground">Covers</dt>
              <dd>
                {s.supplier_name} and the {plural(flag.factory_ids.length, 'factory', 'factories')} it had when reported (
                {flag.factory_ids.join(', ') || 'none'}). Those stay flagged even if they move to another supplier.
              </dd>
            </dl>
            {impact && impact.confirmed_toys + impact.possible_toys > 0 ? (
              <p className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <span className="text-muted-foreground">Effect on {finisherName}:</span>
                {(['CONFIRMED', 'POSSIBLE'] as const).map((st) => {
                  const S = STATUS[st]
                  return (
                    <span key={st} className={cn('inline-flex items-center gap-1.5 font-medium', S.text)}>
                      <S.icon className="size-4" aria-hidden />
                      <span className="tabular-nums">{st === 'CONFIRMED' ? impact.confirmed_toys : impact.possible_toys}</span>
                      {S.label}
                    </span>
                  )
                })}
                <Link
                  to="/f/$finisherId/toys"
                  params={{ finisherId }}
                  search={{ supplier: s.supplier_id }}
                  className="inline-flex items-center gap-1 font-medium hover:underline"
                >
                  View affected toys <ArrowRight className="size-3.5" aria-hidden />
                </Link>
              </p>
            ) : (
              <p className="text-muted-foreground">None of {finisherName}'s toys use this supplier.</p>
            )}
          </div>
        ) : (
          <p className="mt-2 text-sm text-muted-foreground">
            {s.part_count === 0
              ? 'This supplier has no factories or parts on record.'
              : s.finisher_toy_count === 0
                ? `${finisherName} doesn't use ${s.supplier_name} in any toy.`
                : `Used in ${s.finisher_toy_count} of ${finisherName}'s toys. Reporting shows the impact before anything is saved.`}
          </p>
        )}
      </section>

      <div className="grid gap-8 lg:grid-cols-3">
        <div className="space-y-8 lg:col-span-2">
          <Section title="Your toys using this supplier" count={s.toys.length} note="Status reflects all current flags, not only this supplier.">
            {s.toys.length === 0 ? (
              <Empty>{finisherName} doesn't use this supplier in any toy.</Empty>
            ) : (
              <ShowMore items={s.toys}>
                {(shown) => (
                  <DataFrame>
                    <ul className="divide-y">
                      {shown.map((t) => (
                        <li key={t.toy_id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5 text-sm">
                          <StatusBadge status={t.status} className="w-28" />
                          <Link
                            to="/f/$finisherId/toys/$toyId"
                            params={{ finisherId, toyId: t.toy_id }}
                            className="font-medium hover:underline"
                          >
                            {t.toy_name}
                          </Link>
                          <span className="font-mono text-xs text-muted-foreground">{t.toy_id}</span>
                          <span className="ml-auto text-xs text-muted-foreground">via {t.via_part_ids.join(', ')}</span>
                        </li>
                      ))}
                    </ul>
                  </DataFrame>
                )}
              </ShowMore>
            )}
          </Section>

          <Section title="Parts supplied" count={s.parts.length}>
            {s.parts.length === 0 ? (
              <Empty>No parts on record.</Empty>
            ) : (
              <DataFrame>
                <Table>
                  <TableHeader>
                    <TableRow className="hover:bg-transparent">
                      <TableHead className="pl-4">Part</TableHead>
                      <TableHead>Factory</TableHead>
                      <TableHead className="text-right">Unit cost</TableHead>
                      <TableHead className="pr-4">Sourcing</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {s.parts.map((p) => (
                      <TableRow key={p.part_id + p.factory_id}>
                        <TableCell className="pl-4">
                          {p.part_name}
                          <span className="ml-2 font-mono text-xs text-muted-foreground">{p.part_id}</span>
                        </TableCell>
                        <TableCell className="font-mono text-xs">{p.factory_id}</TableCell>
                        <TableCell className="text-right tabular-nums">{fmtUSD(p.unit_cost_cents)}</TableCell>
                        <TableCell className="pr-4">
                          {p.other_sources.length ? (
                            <Badge variant="outline" title="This part is made by two suppliers.">
                              Also from {p.other_sources.map((o) => o.supplier_name).join(', ')}
                            </Badge>
                          ) : (
                            <span className="text-muted-foreground">Single source</span>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </DataFrame>
            )}
          </Section>
        </div>

        <aside className="space-y-8">
          <Section title="Factories" count={s.factories.length}>
            {s.factories.length === 0 ? (
              <Empty>No factories on record.</Empty>
            ) : (
              <ul className="space-y-3 text-sm">
                {s.factories.map((f) => (
                  <li key={f.factory_id}>
                    <p>
                      {f.factory_name}
                      <span className="ml-2 font-mono text-xs text-muted-foreground">{f.factory_id}</span>
                    </p>
                    <p className="text-muted-foreground">
                      {f.address_line ? (
                        `${f.address_line}, ${f.city}, ${f.country}`
                      ) : (
                        <span className="inline-flex items-center gap-1 text-status-possible">
                          <TriangleAlert className="size-3.5" aria-hidden /> Address missing, {f.country}
                        </span>
                      )}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Section>

          {s.related.length > 0 && (
            <Section title="Probable sister companies" count={s.related.length}
              note="Same name apart from the last word, so probably the same owner. Never suggested as a replacement while this supplier is flagged.">
              <ul className="space-y-2 text-sm">
                {s.related.map((r) => (
                  <li key={r.supplier_id} className="flex flex-wrap items-center gap-x-3">
                    <Link
                      to="/f/$finisherId/suppliers/$supplierId"
                      params={{ finisherId, supplierId: r.supplier_id }}
                      className="font-medium hover:underline"
                    >
                      {r.supplier_name}
                    </Link>
                    {r.flag_status && (
                      <span className="inline-flex items-center gap-1 text-xs font-medium text-status-confirmed">
                        <Flag className="size-3.5" aria-hidden /> {r.flag_status === 'verified' ? 'Verified' : 'Reported'}
                      </span>
                    )}
                    <span className="ml-auto text-xs text-muted-foreground">{plural(r.finisher_toy_count, 'of your toys', 'of your toys')}</span>
                  </li>
                ))}
              </ul>
            </Section>
          )}

          <Section title="History">
            {s.flags.length === 0 ? (
              <Empty>Never flagged.</Empty>
            ) : (
              <ol className="space-y-4 border-l pl-4 text-sm">
                {s.flags.flatMap((f) =>
                  [
                    f.cleared_at && { k: 'c', title: f.cleared_by_finisher_id && f.cleared_by_finisher_id === f.flagged_by_finisher_id && !f.verified_at ? 'Retracted' : 'Cleared', at: f.cleared_at, by: f.cleared_by_finisher_id, note: f.clear_note },
                    f.clear_requested_at && { k: 'q', title: 'Clearance requested', at: f.clear_requested_at, by: f.clear_requested_by_finisher_id, note: f.clear_request_note },
                    f.verified_at && { k: 'v', title: 'Verified', at: f.verified_at, by: f.verified_by_finisher_id, note: f.verification_note, red: true },
                    { k: 'r', title: f.related_to_supplier_id ? `Reported with ${s.related.find((r) => r.supplier_id === f.related_to_supplier_id)?.supplier_name ?? f.related_to_supplier_id}` : 'Reported', at: f.flagged_at, by: f.flagged_by_finisher_id, note: f.reason, red: true },
                  ]
                    .filter((e) => !!e)
                    .map((e) => (
                      <li key={f.id + e.k}>
                        <p className={cn('font-medium', 'red' in e && e.red && 'text-status-confirmed')}>{e.title}</p>
                        <p className="text-xs text-muted-foreground">
                          {fmtDateTime(e.at)}, by {nameOf(e.by)}
                        </p>
                        <p className="mt-1">“{e.note}”</p>
                      </li>
                    )),
                )}
              </ol>
            )}
          </Section>
        </aside>
      </div>
    </>
  )
}

function Section({ title, count, note, children }: { title: string; count?: number; note?: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <div>
        <h2 className="flex items-baseline gap-2 font-semibold">
          {title}
          {count !== undefined && <span className="text-sm font-normal text-muted-foreground tabular-nums">{count}</span>}
        </h2>
        {note && <p className="text-xs text-muted-foreground">{note}</p>}
      </div>
      {children}
    </section>
  )
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-xl border border-dashed p-6 text-center text-sm text-muted-foreground">{children}</p>
}
