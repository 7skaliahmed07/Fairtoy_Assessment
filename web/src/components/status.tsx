import { CircleCheck, OctagonX, TriangleAlert, type LucideIcon } from 'lucide-react'
import type { Status } from '@/api/types'
import { cn } from '@/lib/utils'

export const RANK: Record<Status, number> = { CLEAR: 0, POSSIBLE: 1, CONFIRMED: 2 }

export const STATUS: Record<Status, { label: string; icon: LucideIcon; text: string; bg: string; rail: string; help: string }> = {
  CONFIRMED: {
    label: 'Confirmed',
    icon: OctagonX,
    text: 'text-status-confirmed',
    bg: 'bg-status-confirmed/10 border-status-confirmed/25',
    rail: 'border-l-status-confirmed',
    help: 'This toy contains a part that only comes from a flagged supplier. Retailers will halt orders until it is recalled.',
  },
  POSSIBLE: {
    label: 'Possible',
    icon: TriangleAlert,
    text: 'text-status-possible',
    bg: 'bg-status-possible/10 border-status-possible/25',
    rail: 'border-l-status-possible',
    help: "This toy uses a part made by a flagged supplier and by another supplier. Our data can't tell which one supplied your units. Check your purchase records.",
  },
  CLEAR: {
    label: 'Clear',
    icon: CircleCheck,
    text: 'text-status-clear',
    bg: 'bg-status-clear/10 border-status-clear/25',
    rail: 'border-l-status-clear',
    help: 'No part in this toy comes from a flagged supplier.',
  },
}

/**
 * Icon + word, never colour alone. `quiet` (default) is for rows and lists, so a long list of
 * Confirmed toys doesn't become a wall of red; `pill` is for the one status that heads a page.
 */
export function StatusBadge({ status, variant = 'quiet', className }: {
  status: Status
  variant?: 'quiet' | 'pill'
  className?: string
}) {
  const s = STATUS[status]
  return (
    <span
      title={s.help}
      className={cn(
        'inline-flex items-center gap-1.5 text-sm font-medium whitespace-nowrap',
        status === 'CLEAR' && variant === 'quiet' ? 'text-muted-foreground' : s.text,
        variant === 'pill' && cn('rounded-full border px-2.5 py-0.5', s.bg),
        className,
      )}
    >
      <s.icon className={cn('size-4', s.text)} aria-hidden />
      {s.label}
    </span>
  )
}

/** Icon only, with the status as screen-reader text; for dense inline lists next to a name. */
export function StatusIcon({ status }: { status: Status }) {
  const s = STATUS[status]
  return (
    <span title={s.label} className="inline-flex">
      <s.icon className={cn('size-4', s.text)} aria-hidden />
      <span className="sr-only">{s.label}</span>
    </span>
  )
}
