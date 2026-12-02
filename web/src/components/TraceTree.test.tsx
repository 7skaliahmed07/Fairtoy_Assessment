import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { BomLine } from '@/api/types'
import { renderWithProviders } from '@/test/render'
import { TraceTree } from './TraceTree'

// T3: TOY-0092 Comet Fort with SUP-011 flagged (04 §5.3 X8): one dual-sourced POSSIBLE line.
const prt0028: BomLine = {
  part_id: 'PRT-0028',
  part_name: 'LED array',
  quantity: 5,
  status: 'POSSIBLE',
  sources: [
    {
      supplier_id: 'SUP-011', supplier_name: 'Kalpa Works', factory_id: 'FAC-0051',
      factory_name: 'Kalpa Works — Ningbo Plant', address_line: '391 Export Processing Zone', city: 'Ningbo',
      country: 'China', unit_cost_cents: 610, flagged: true, flag_id: 1, flag_supplier_id: 'SUP-011', flagged_via: 'supplier',
    },
    {
      supplier_id: 'SUP-040', supplier_name: 'Anhui Manufacturing', factory_id: 'FAC-0185',
      factory_name: 'Anhui Manufacturing — Dongguan Plant', address_line: null, city: null,
      country: 'China', unit_cost_cents: 741, flagged: false, flag_id: null, flag_supplier_id: null, flagged_via: null,
    },
  ],
}

describe('TraceTree', () => {
  it('shows a dual-sourced possible line with one flagged and one clean source', async () => {
    await renderWithProviders(<TraceTree lines={[prt0028]} finisherId="FIN-004" />)
    const line = (await screen.findByText('LED array')).closest('li')!
    expect(line.className).toContain('border-dashed')
    expect(within(line).getByText('Possible · 1 of 2 sources flagged')).toBeInTheDocument()
    expect(within(line).getByText('× 5 per toy')).toBeInTheDocument()

    const kalpa = within(line).getByRole('link', { name: 'Kalpa Works' })
    expect(kalpa).toHaveAttribute('href', '/f/FIN-004/suppliers/SUP-011')
    expect(kalpa.closest('li')).toHaveTextContent('flagged')
    expect(kalpa.closest('li')).toHaveTextContent('$6.10')

    const anhui = within(line).getByRole('link', { name: 'Anhui Manufacturing' }).closest('li')!
    expect(anhui).toHaveTextContent('not flagged')
    expect(anhui).toHaveTextContent('address missing')
    expect(within(line).getByText(/doesn't say which source/)).toBeInTheDocument()
  })
})
