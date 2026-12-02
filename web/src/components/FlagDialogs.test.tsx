import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { createRef } from 'react'
import { describe, expect, it } from 'vitest'
import type { FlagOut, FlagPreview } from '@/api/types'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/setup'
import { FlagDialog, FlagReview } from './FlagDialogs'

// FIN-004 + SUP-011 (04 §5.3 X5): 19 confirmed, 3 possible, 20 clear after flagging.
const bucket = (toys: number) => ({ toys, units_per_year: toys * 1_000_000, annual_revenue_cents: toys * 100_000_000 })
const preview: FlagPreview = {
  finisher_id: 'FIN-004',
  supplier_id: 'SUP-011',
  also: [],
  before: { CONFIRMED: bucket(0), POSSIBLE: bucket(0), CLEAR: bucket(42) },
  after: { CONFIRMED: bucket(19), POSSIBLE: bucket(3), CLEAR: bucket(20) },
  changed_toys: [
    { toy_id: 'TOY-0220', toy_name: 'Marble Rover', from_status: 'CLEAR', to_status: 'CONFIRMED', annual_revenue_cents: 4_109_469_672 },
    { toy_id: 'TOY-0092', toy_name: 'Comet Fort', from_status: 'CLEAR', to_status: 'POSSIBLE', annual_revenue_cents: 2_322_594_792 },
  ],
  other_finishers: [{ finisher_id: 'FIN-001', finisher_name: 'Brightwell Toys', newly_confirmed: 20, newly_possible: 2 }],
}

async function openDialog(onFlag: (body: unknown) => Response) {
  const posted: unknown[] = []
  server.use(
    http.get('*/api/finishers/FIN-004/suppliers/SUP-011/flag-preview', () => HttpResponse.json(preview)),
    http.post('*/api/suppliers/SUP-011/flag', async ({ request }) => {
      const body = await request.json()
      posted.push(body)
      return onFlag(body)
    }),
  )
  await renderWithProviders(
    <FlagDialog
      supplierId="SUP-011"
      supplierName="Kalpa Works"
      finisherName="Arbor & Finch"
      finisherId="FIN-004"
      usedByFinisher={22}
      related={[]}
      returnFocus={createRef()}
    />,
  )
  await userEvent.click(await screen.findByRole('button', { name: /Report child labour/ }))
  return posted
}

describe('FlagDialog', () => {
  it('requires a reason, then sends it with the finisher and closes', async () => {
    const posted = await openDialog(() => HttpResponse.json({ flags: [] }, { status: 201 }))
    expect(await screen.findByText(/19 toys Confirmed/)).toBeInTheDocument()
    expect(screen.getByText(/Also changes 1 other finisher's catalogue \(22 toys\)/)).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText(/Evidence/), 'abc')
    await userEvent.click(screen.getByRole('button', { name: 'Report Kalpa Works' }))
    expect(screen.getByText('Add the evidence so others can verify this report.')).toBeInTheDocument()
    expect(posted).toEqual([])

    await userEvent.type(screen.getByLabelText(/Evidence/), ' audit AR-114')
    await userEvent.click(screen.getByRole('button', { name: 'Report Kalpa Works' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(posted).toEqual([{ reason: 'abc audit AR-114', flagged_by_finisher_id: 'FIN-004', also_flag: [] }])
  })

  it('closes on 409 when someone else already flagged the supplier', async () => {
    await openDialog(() =>
      HttpResponse.json(
        { error: { code: 'SUPPLIER_ALREADY_FLAGGED', message: 'already flagged', details: null } },
        { status: 409 },
      ),
    )
    await userEvent.type(screen.getByLabelText(/Evidence/), 'audit AR-114')
    await userEvent.click(screen.getByRole('button', { name: 'Report Kalpa Works' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })
})

const reported: FlagOut = {
  id: 7, supplier_id: 'SUP-011', status: 'reported', reason: 'audit AR-114', flagged_by_finisher_id: 'FIN-004',
  flagged_at: '2026-10-26T10:00:00Z', related_to_supplier_id: null, factory_ids: ['FAC-0051'],
  verified_by_finisher_id: null, verified_at: null, verification_note: null, clear_requested_by_finisher_id: null,
  clear_requested_at: null, clear_request_note: null, cleared_by_finisher_id: null, cleared_at: null, clear_note: null,
}
const names: Record<string, string> = { 'FIN-004': 'Arbor & Finch', 'FIN-002': 'Kestrel Play' }

describe('FlagReview offers only what the acting finisher may do', () => {
  const review = (finisherId: string, flag: FlagOut) =>
    renderWithProviders(
      <FlagReview supplierId="SUP-011" supplierName="Kalpa Works" finisherName={names[finisherId]}
        finisherId={finisherId} flag={flag} nameOf={(f) => (f && names[f]) || ''} returnFocus={createRef()} />,
    )

  it('lets the reporter retract an unverified report', async () => {
    await review('FIN-004', reported)
    expect(await screen.findByRole('button', { name: 'Retract report…' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Verify/ })).not.toBeInTheDocument()
  })

  it('lets another finisher verify, and says who can retract', async () => {
    await review('FIN-002', reported)
    expect(await screen.findByRole('button', { name: 'Verify report…' })).toBeInTheDocument()
    expect(screen.getByText('Only Arbor & Finch, who reported it, can retract it.')).toBeInTheDocument()
  })

  it('needs a second finisher to confirm a clearance request', async () => {
    const pending = { ...reported, status: 'verified' as const, verified_by_finisher_id: 'FIN-002', verified_at: reported.flagged_at,
      verification_note: 'ok', clear_requested_by_finisher_id: 'FIN-004', clear_requested_at: reported.flagged_at, clear_request_note: 'fixed' }
    await review('FIN-004', pending)
    expect(await screen.findByText(/Waiting for another finisher to confirm it/)).toBeInTheDocument()
  })
})
