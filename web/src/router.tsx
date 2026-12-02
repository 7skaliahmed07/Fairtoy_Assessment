import type { QueryClient } from '@tanstack/react-query'
import {
  createRootRouteWithContext,
  createRoute,
  createRouter,
  Navigate,
  Outlet,
  type RouterHistory,
} from '@tanstack/react-router'
import { z } from 'zod'
import { AppShell } from '@/components/AppShell'
import { NotFound } from '@/components/NotFound'
import { Toaster } from '@/components/ui/sonner'
import { ResponsePlanPage } from '@/pages/ResponsePlanPage'
import { SupplierDetailPage } from '@/pages/SupplierDetailPage'
import { SuppliersPage } from '@/pages/SuppliersPage'
import { ToyDetailPage } from '@/pages/ToyDetailPage'
import { ToysPage } from '@/pages/ToysPage'
import { AnalyticsPage } from '@/pages/AnalyticsPage'



export const LAST_FINISHER_KEY = 'fairtoy:finisher'

function lastFinisher(): string {
  try {
    return localStorage.getItem(LAST_FINISHER_KEY) ?? 'FIN-001'
  } catch {
    return 'FIN-001'
  }
}

export const toysSearch = z.object({
  status: z.enum(['affected', 'confirmed', 'possible', 'clear']).optional(), // affected = Confirmed ∪ Possible
  supplier: z.string().optional(),
  q: z.string().optional(),
  sort: z.string().optional(), // 'col' | '-col'
  page: z.number().int().min(1).optional(),
})

export const suppliersSearch = z.object({
  flag: z.enum(['flagged', 'unflagged']).optional(),
  q: z.string().optional(),
  page: z.number().int().min(1).optional(),
})

const rootRoute = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: () => (
    <>
      <Outlet />
      <Toaster richColors closeButton />
    </>
  ),
  notFoundComponent: () => <NotFound />,
})

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: () => <Navigate to="/f/$finisherId" params={{ finisherId: lastFinisher() }} replace />,
})

const finisherRoute = createRoute({ getParentRoute: () => rootRoute, path: 'f/$finisherId', component: AppShell })

const finisherIndexRoute = createRoute({ getParentRoute: () => finisherRoute, path: '/', component: ResponsePlanPage })

const toysRoute = createRoute({
  getParentRoute: () => finisherRoute,
  path: 'toys',
  validateSearch: toysSearch,
  component: ToysPage,
})

const toyRoute = createRoute({ getParentRoute: () => finisherRoute, path: 'toys/$toyId', component: ToyDetailPage })

const suppliersRoute = createRoute({
  getParentRoute: () => finisherRoute,
  path: 'suppliers',
  validateSearch: suppliersSearch,
  component: SuppliersPage,
})

const supplierRoute = createRoute({
  getParentRoute: () => finisherRoute,
  path: 'suppliers/$supplierId',
  component: SupplierDetailPage,
})

const analyticsRoute = createRoute({
  getParentRoute: () => finisherRoute,
  path: 'analytics',
  component: AnalyticsPage,
})


export const routeTree = rootRoute.addChildren([
  indexRoute,
  finisherRoute.addChildren([finisherIndexRoute, toysRoute, toyRoute, suppliersRoute, supplierRoute, analyticsRoute,
]),
])

export function createAppRouter({ queryClient, history }: { queryClient: QueryClient; history?: RouterHistory }) {
  return createRouter({ routeTree, context: { queryClient }, history, defaultPreload: 'intent', scrollRestoration: true })
}

declare module '@tanstack/react-router' {
  interface Register {
    router: ReturnType<typeof createAppRouter>
  }
}
