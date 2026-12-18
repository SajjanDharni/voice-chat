import { API_URL } from '@/config'

/** An API call that failed, with the backend's message when it sent one. */
export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

type ValidationProblem = { loc: (string | number)[]; msg: string }

const describe = (status: number, body: unknown): string => {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const problem = detail[0] as ValidationProblem
    const field = problem.loc.filter((part) => part !== 'body').join('.')
    return field ? `${field}: ${problem.msg}` : problem.msg
  }
  return `Request failed (${status})`
}

/** Calls the backend and returns its JSON body (or undefined for 204). Throws ApiError on any other status. */
export const request = async <T>(path: string, init: RequestInit = {}): Promise<T> => {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init.headers },
  })
  if (response.status === 204) return undefined as T
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, describe(response.status, body))
  return body as T
}
