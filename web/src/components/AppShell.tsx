import { useQuery } from '@tanstack/react-query'
import { getRouteApi, Link, Outlet, useLocation, useNavigate } from '@tanstack/react-router'
import { ShieldCheck } from 'lucide-react'
import { useEffect } from 'react'
import { finishersQuery, summaryQuery } from '@/api/queries'
import { NotFound } from '@/components/NotFound'
import { ThemeToggle } from '@/components/ThemeToggle'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { cn } from '@/lib/utils'
import { LAST_FINISHER_KEY } from '@/router'

const route = getRouteApi('/f/$finisherId')

export function AppShell() {
  const { finisherId } = route.useParams()
  const finishers = useQuery(finishersQuery)
  const summary = useQuery(summaryQuery(finisherId))
  const navigate = useNavigate()
  const { pathname } = useLocation()
  // const section = pathname.includes('/suppliers') ? 'suppliers' : pathname.includes('/toys') ? 'toys' : 'plan'
  const section = pathname.includes('/analytics')
  ? 'analytics'
  : pathname.includes('/suppliers')
    ? 'suppliers'
    : pathname.includes('/toys')
      ? 'toys'
      : 'plan'
  const known = finishers.data?.some((f) => f.finisher_id === finisherId)

  useEffect(() => {
    if (!known) return
    try {
      localStorage.setItem(LAST_FINISHER_KEY, finisherId)
    } catch {
      /* private mode: fine */
    }
  }, [finisherId, known])

  const s = summary.data
  const affected = s ? s.by_status.CONFIRMED.toys + s.by_status.POSSIBLE.toys : 0
  const nav = [
    { key: 'plan', to: '/f/$finisherId', label: 'Response plan', count: affected, alert: (s?.by_status.CONFIRMED.toys ?? 0) > 0 },
    { key: 'toys', to: '/f/$finisherId/toys', label: 'Toys', count: s?.toy_count, alert: false },
    { key: 'suppliers', to: '/f/$finisherId/suppliers', label: 'Suppliers', count: s?.flagged_supplier_count, alert: (s?.flagged_supplier_count ?? 0) > 0 },
    { key: 'analytics', to: '/f/$finisherId/analytics', label: 'Analytics',  count: undefined, alert: false},
  ] as const

  return (
    <div className="min-h-[100dvh] bg-background">
      <header className="sticky top-0 z-20 border-b bg-background/90 backdrop-blur supports-[backdrop-filter]:bg-background/75">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-4 md:px-6">
          <Link to="/f/$finisherId" params={{ finisherId }} className="flex items-center gap-2 font-semibold tracking-tight">
            <ShieldCheck className="size-5" aria-hidden />
            <span className="hidden sm:inline">FairToy</span>
          </Link>
          <nav className="flex min-w-0 items-center gap-1 overflow-x-auto text-sm" aria-label="Sections">
            {nav.map((n) => (
              <Link
                key={n.key}
                to={n.to}
                params={{ finisherId }}
                className={cn(
                  'flex items-center gap-2 rounded-md px-3 py-1.5 whitespace-nowrap text-muted-foreground transition-colors hover:text-foreground',
                  section === n.key && 'bg-muted text-foreground',
                )}
              >
                {n.label}
                {n.count !== undefined && n.count > 0 && (
                  <span
                    className={cn(
                      'rounded-full px-1.5 text-xs tabular-nums',
                      n.alert ? 'bg-status-confirmed/15 text-status-confirmed' : 'bg-muted-foreground/10 text-muted-foreground',
                    )}
                  >
                    {n.count}
                  </span>
                )}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <Select
              value={known ? finisherId : undefined}
              // Same section, new finisher; entity ids are dropped (a toy may not belong to the new finisher).
              onValueChange={(fid) =>
                navigate({ to: section === 'plan' ? '/f/$finisherId' : `/f/$finisherId/${section}`, params: { finisherId: fid } })
              }
            >
              <SelectTrigger className="w-44 md:w-56" aria-label="Finisher">
                <SelectValue placeholder="Choose a finisher" />
              </SelectTrigger>
              <SelectContent align="end">
                {finishers.data?.map((f) => (
                  <SelectItem key={f.finisher_id} value={f.finisher_id}>
                    {f.finisher_name}
                    <span className="font-mono text-xs text-muted-foreground">{f.finisher_id}</span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <ThemeToggle />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8 md:px-6">
        {finishers.isSuccess && !known ? <NotFound what="finisher" /> : <Outlet />}
      </main>
    </div>
  )
}
