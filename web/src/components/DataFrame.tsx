import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** The one container for tables: hairline border, soft radius, header row tinted by the table itself. */
export function DataFrame({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        'overflow-hidden rounded-xl border bg-card [&_thead_tr]:bg-muted/50 [&_th]:h-10 [&_th]:text-xs [&_th]:font-medium [&_th]:text-muted-foreground',
        className,
      )}
    >
      {children}
    </div>
  )
}
