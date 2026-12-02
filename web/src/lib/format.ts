// Every money formatter takes integer cents (D6).
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })
const usdCompact = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  notation: 'compact',
  minimumSignificantDigits: 3,
  maximumSignificantDigits: 3,
})
const units = new Intl.NumberFormat('en-US')
const unitsCompact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumSignificantDigits: 3 })
const delta = new Intl.NumberFormat('en-US', { signDisplay: 'exceptZero' })
const dateTime = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' })

export const fmtUSD = (cents: number) => usd.format(cents / 100)
export const fmtUSDCompact = (cents: number) => usdCompact.format(cents / 100)
export const fmtUnits = (n: number) => units.format(n)
export const fmtUnitsCompact = (n: number) => unitsCompact.format(n)
export const fmtDelta = (n: number) => delta.format(n).replace('-', '−')
export const fmtDateTime = (iso: string) => dateTime.format(new Date(iso))
export const plural = (n: number, one: string, many = one + 's') => `${fmtUnits(n)} ${n === 1 ? one : many}`
