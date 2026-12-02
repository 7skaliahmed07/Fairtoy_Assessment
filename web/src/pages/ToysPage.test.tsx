import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createMemoryHistory, RouterProvider } from '@tanstack/react-router'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { StrictMode } from 'react'
import { describe, expect, it } from 'vitest'
import type { ExposureSummary, Finisher, ToyRow } from '@/api/types'
import { TooltipProvider } from '@/components/ui/tooltip'
import { createAppRouter } from '@/router'
import { server } from '@/test/setup'

const toys: ToyRow[] = Array.from({ length: 35 }, (_, i) => ({
  finisher_id: 'FIN-005',
  toy_id: `TOY-${String(i + 1).padStart(4, '0')}`,
  toy_name: `Toy ${i + 1}`,
  retail_price_cents: 1_000 + i,
  units_per_year: 100_000 - i,
  annual_revenue_cents: (1_000 + i) * (100_000 - i),
  part_count: 30,
  affected_part_count: 0,
  status: 'CLEAR',
  flagged_supplier_ids: [],
  shared_with_finisher_ids: [],
}))
const bucket = { toys: 0, units_per_year: 0, annual_revenue_cents: 0 }
const summary: ExposureSummary = {
  finisher_id: 'FIN-005', toy_count: 35, total_annual_revenue_cents: 0, flagged_supplier_count: 0,
  by_status: { CONFIRMED: bucket, POSSIBLE: bucket, CLEAR: { ...bucket, toys: 35 } }, flagged_suppliers: [],
}
const finishers: Finisher[] = [{ finisher_id: 'FIN-005', finisher_name: 'Halcyon Toyworks', hq_country: 'Denmark', toy_count: 35 }]

async function renderApp(url: string) {
  server.use(
    http.get('*/api/finishers', () => HttpResponse.json(finishers)),
    http.get('*/api/finishers/FIN-005/summary', () => HttpResponse.json(summary)),
    http.get('*/api/finishers/FIN-005/toys', () => HttpResponse.json(toys)),
    http.get('*/api/finishers/FIN-005/suppliers', () => HttpResponse.json([])),
  )
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createAppRouter({ queryClient, history: createMemoryHistory({ initialEntries: [url] }) })
  render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <TooltipProvider>
          <RouterProvider router={router} />
        </TooltipProvider>
      </QueryClientProvider>
    </StrictMode>,
  )
  return router
}

// Page lives in the URL: Next, deep links (?page=3) and a sort change resetting to page 1, through the real router.
describe('toys pagination', () => {
  it('moves through pages from the URL and the Next button', async () => {
    const router = await renderApp('/f/FIN-005/toys')
    expect(await screen.findByText('Showing 1 to 15 of 35 toys')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /Next/ }))
    expect(await screen.findByText('Showing 16 to 30 of 35 toys')).toBeInTheDocument()
    expect(screen.getByText('Toy 16')).toBeInTheDocument()
    expect(router.state.location.search).toMatchObject({ page: 2 })

    await userEvent.click(screen.getByRole('button', { name: /Next/ }))
    expect(await screen.findByText('Showing 31 to 35 of 35 toys')).toBeInTheDocument()
  })

  it('goes back to page 1 when the sort changes', async () => {
    await renderApp('/f/FIN-005/toys?page=3')
    expect(await screen.findByText('Showing 31 to 35 of 35 toys')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Price/ }))
    expect(await screen.findByText('Showing 1 to 15 of 35 toys')).toBeInTheDocument()
  })
})
