import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { clampPage, Pager } from './Pager'

describe('Pager', () => {
  it('shows the range and moves pages', async () => {
    const onPage = vi.fn()
    render(<Pager page={2} total={37} noun="toys" onPage={onPage} />)
    expect(screen.getByText('Showing 16 to 30 of 37 toys')).toBeInTheDocument()
    expect(screen.getByText('Page 2 of 3')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Next/ }))
    expect(onPage).toHaveBeenCalledWith(3)
  })

  it('clamps a page that a filter made out of range', () => {
    expect(clampPage(5, 20)).toBe(2)
    expect(clampPage(undefined, 0)).toBe(1)
  })
})
