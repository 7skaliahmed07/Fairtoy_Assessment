// No constructor parameter properties: the Vite template sets erasableSyntaxOnly.
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

const UNREACHABLE = "Can't reach the FairToy API at localhost:8000. Is the backend running?"

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch('/api' + path, init)
  } catch {
    throw new ApiError(0, 'NETWORK', UNREACHABLE)
  }
  if (res.ok) return res.json() as Promise<T>
  const text = await res.text()
  let body: { error?: { code: string; message: string } } | undefined
  try {
    body = JSON.parse(text)
  } catch {
    body = undefined
  }
  if (body?.error) throw new ApiError(res.status, body.error.code, body.error.message)
  // Vite's proxy answers an empty 500/502 when the backend is down.
  if (res.status >= 500) throw new ApiError(0, 'NETWORK', UNREACHABLE)
  throw new ApiError(res.status, 'HTTP_' + res.status, res.statusText)
}

export const get = <T>(path: string) => request<T>(path)

export const post = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
