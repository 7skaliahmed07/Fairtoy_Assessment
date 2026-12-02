import { Link } from '@tanstack/react-router'
import { Check, Flag, Info, TriangleAlert } from 'lucide-react'
import type { BomLine, Source } from '@/api/types'
import { STATUS } from '@/components/status'
import { fmtUSD } from '@/lib/format'
import { cn } from '@/lib/utils'

// Solid rail = confirmed, dashed = possible: readable in greyscale, not only by colour.
const RAIL = {
  CONFIRMED: 'border-l-4 border-l-status-confirmed',
  POSSIBLE: 'border-l-4 border-dashed border-l-status-possible',
  CLEAR: 'border-l-4 border-l-transparent',
} as const

function lineLabel(line: BomLine): string {
  const n = line.sources.length
  const k = line.sources.filter((s) => s.flagged).length
  if (line.status === 'CONFIRMED') return n === 1 ? 'Confirmed · single source' : `Confirmed · all ${n} sources flagged`
  if (line.status === 'POSSIBLE') return `Possible · ${k} of ${n} sources flagged`
  return n === 1 ? 'Single source' : `${n} sources`
}

/** Toy → BOM line (qty) → source → supplier / factory. Solid rail = confirmed, dashed = possible. */
export function TraceTree({ lines, finisherId }: { lines: BomLine[]; finisherId: string }) {
  return (
    <ul className="divide-y overflow-hidden rounded-xl border bg-card" aria-label="Bill of materials trace">
      {lines.map((line) => {
        const S = STATUS[line.status]
        return (
          <li key={line.part_id} className={cn('px-4 py-3', RAIL[line.status])}>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div className="flex items-baseline gap-2">
                {line.status !== 'CLEAR' && <S.icon className={cn('size-4 self-center', S.text)} aria-hidden />}
                <span className="font-mono text-xs text-muted-foreground">{line.part_id}</span>
                <span className="font-medium">{line.part_name}</span>
                <span className="text-sm text-muted-foreground">× {line.quantity} per toy</span>
              </div>
              <span className={cn('text-xs font-medium', line.status === 'CLEAR' ? 'text-muted-foreground' : S.text)}>
                {lineLabel(line)}
              </span>
            </div>
            <ul className="mt-2 ml-1.5 space-y-1.5 border-l pl-4 text-sm">
              {line.sources.map((src) => (
                <SourceRow key={src.factory_id} src={src} finisherId={finisherId} />
              ))}
            </ul>
            {line.status === 'POSSIBLE' && (
              <p className="mt-1.5 flex items-center gap-1.5 text-xs text-muted-foreground">
                <Info className="size-3.5" aria-hidden />
                The bill of materials doesn't say which source supplied this toy's units.
              </p>
            )}
          </li>
        )
      })}
    </ul>
  )
}

function SourceRow({ src, finisherId }: { src: Source; finisherId: string }) {
  const place = [src.address_line, src.city].filter(Boolean).join(', ')
  return (
    <li className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
      {src.flagged ? (
        <span
          className="inline-flex items-center gap-1 text-xs font-semibold text-status-confirmed"
          title={src.flagged_via === 'factory' ? `This factory was ${src.flag_supplier_id}'s when that supplier was flagged` : undefined}
        >
          <Flag className="size-3.5" aria-hidden /> {src.flagged_via === 'factory' ? `flagged with ${src.flag_supplier_id}'s factory` : 'flagged'}
        </span>
      ) : (
        <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
          <Check className="size-3.5" aria-hidden /> not flagged
        </span>
      )}
      <Link
        to="/f/$finisherId/suppliers/$supplierId"
        params={{ finisherId, supplierId: src.supplier_id }}
        className="font-medium hover:underline"
      >
        {src.supplier_name}
      </Link>
      <span className="text-muted-foreground">
        · {src.factory_id} {src.factory_name},{' '}
        {place ? (
          `${place}, `
        ) : (
          <>
            <span className="inline-flex items-center gap-0.5 text-status-possible">
              <TriangleAlert className="size-3" aria-hidden /> address missing,
            </span>{' '}
          </>
        )}
        {src.country}
      </span>
      <span className="ml-auto text-xs text-muted-foreground tabular-nums" title="Unit cost as supplied">
        {fmtUSD(src.unit_cost_cents)}
      </span>
    </li>
  )
}
