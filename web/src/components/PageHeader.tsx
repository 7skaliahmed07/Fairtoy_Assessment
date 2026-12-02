import { ChevronRight } from 'lucide-react'
import { Fragment, type ReactNode } from 'react'

/** One structure for every page: optional breadcrumb, title, one-sentence description, actions on the right. */
export function PageHeader({ title, description, crumbs, actions, aside }: {
  title: ReactNode
  description?: ReactNode
  crumbs?: ReactNode[] // typed <Link>s, so route params stay checked
  actions?: ReactNode
  aside?: ReactNode
}) {
  return (
    <header className="mb-6 space-y-2">
      {crumbs && (
        <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-sm text-muted-foreground">
          {crumbs.map((c, i) => (
            <Fragment key={i}>
              <span className="hover:text-foreground [&_a:hover]:text-foreground">{c}</span>
              <ChevronRight className="size-3.5" aria-hidden />
            </Fragment>
          ))}
        </nav>
      )}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight text-balance">{title}</h1>
          {description && <p className="max-w-[65ch] text-sm text-muted-foreground">{description}</p>}
        </div>
        {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
      </div>
      {aside}
    </header>
  )
}
