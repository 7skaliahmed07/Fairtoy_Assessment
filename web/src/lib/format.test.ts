import { describe, expect, it } from 'vitest'
import { fmtDelta, fmtUSD, fmtUSDCompact, fmtUnits } from './format'

// T11: every money formatter takes integer cents (D6).
describe('format', () => {
  it('formats cents as USD', () => {
    expect(fmtUSDCompact(160_331_886_390)).toBe('$1.60B')
    expect(fmtUSD(2_156)).toBe('$21.56')
    expect(fmtUSD(610)).toBe('$6.10')
  })
  it('formats units and signed deltas', () => {
    expect(fmtUnits(1_906_062)).toBe('1,906,062')
    expect(fmtDelta(9)).toBe('+9')
    expect(fmtDelta(-2)).toBe('−2')
  })
})
