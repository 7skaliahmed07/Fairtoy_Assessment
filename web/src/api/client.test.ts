import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { server } from '@/test/setup'
import { ApiError, get, post } from './client'

describe('client', () => {
  it('parses the error envelope', async () => {
    server.use(
      http.post('*/api/suppliers/SUP-011/flag', () =>
        HttpResponse.json({ error: { code: 'SUPPLIER_ALREADY_FLAGGED', message: 'already', details: null } }, { status: 409 }),
      ),
    )
    await expect(post('/suppliers/SUP-011/flag', { reason: 'x' })).rejects.toMatchObject({
      status: 409,
      code: 'SUPPLIER_ALREADY_FLAGGED',
    })
  })

  it('treats an empty 502 from the dev proxy as the backend being down', async () => {
    server.use(http.get('*/api/finishers', () => new HttpResponse(null, { status: 502 })))
    const err = (await get('/finishers').catch((e: unknown) => e)) as ApiError
    expect(err).toBeInstanceOf(ApiError)
    expect(err.code).toBe('NETWORK')
    expect(err.message).toMatch(/Can't reach the FairToy API/)
  })
})
