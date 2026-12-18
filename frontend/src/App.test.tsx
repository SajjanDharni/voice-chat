import { render, screen } from '@testing-library/react'
import App from './App'

class FakeSocket {
  static OPEN = 1
  readyState = 0
  onopen: (() => void) | null = null
  onmessage: ((event: MessageEvent) => void) | null = null
  onclose: ((event: CloseEvent) => void) | null = null
  send = vi.fn()
  close = vi.fn()
}

/** A fetch that answers /api/agents with `agents` and every other path with an empty list. */
const respondWith = (agents: unknown) =>
  vi.fn((url: string) =>
    Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(url.endsWith('/api/agents') ? agents : []) }),
  )

describe('App', () => {
  beforeEach(() => {
    vi.stubGlobal('WebSocket', FakeSocket)
  })
  afterEach(() => vi.unstubAllGlobals())

  it('opens on the New agent form, prefilled, when there are no agents yet', async () => {
    vi.stubGlobal('fetch', respondWith([]))

    render(<App />)

    expect(await screen.findByRole('form', { name: 'New agent' })).toBeInTheDocument()
    expect(screen.getByLabelText('Name')).toHaveValue('Maya, dental receptionist')
  })

  it('shows the chat for the first agent when there are agents', async () => {
    vi.stubGlobal(
      'fetch',
      respondWith([{ id: 'agt_1', name: 'Maya', contact_name: 'Priya Shah', created_at: '2026-12-18T10:00:00Z' }]),
    )

    render(<App />)

    expect(await screen.findByText('talking to Priya Shah')).toBeInTheDocument()
    expect(screen.getByLabelText('Message')).toBeInTheDocument()
  })
})
