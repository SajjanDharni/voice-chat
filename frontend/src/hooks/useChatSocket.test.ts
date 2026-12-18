import { act, renderHook } from '@testing-library/react'
import { useChatSocket } from './useChatSocket'

class FakeSocket {
  static OPEN = 1
  static all: FakeSocket[] = []
  readyState = 0
  sent: string[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  readonly url: string
  constructor(url: string) {
    this.url = url
    FakeSocket.all.push(this)
  }
  send(data: string) {
    this.sent.push(data)
  }
  close = vi.fn()
  open() {
    this.readyState = 1
    this.onopen?.()
  }
  receive(message: unknown) {
    this.onmessage?.({ data: JSON.stringify(message) })
  }
}

describe('useChatSocket', () => {
  beforeEach(() => {
    FakeSocket.all = []
    vi.useFakeTimers()
    vi.stubGlobal('WebSocket', FakeSocket)
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('sends a message and streams the reply into one item', () => {
    const { result } = renderHook(() => useChatSocket('agt_1'))
    const socket = FakeSocket.all[0]
    act(() => {
      socket.open()
      socket.receive({ type: 'session', session_id: 's1', agent_id: 'agt_1' })
    })

    act(() => result.current.send('Hi'))
    const id = JSON.parse(socket.sent[0]).id
    expect(result.current.busy).toBe(true)
    act(() => {
      socket.receive({ type: 'assistant_delta', reply_to: id, text: 'Hel' })
      socket.receive({ type: 'assistant_delta', reply_to: id, text: 'lo' })
      socket.receive({ type: 'assistant_done', reply_to: id, cancelled: false })
    })

    expect(socket.url).toContain('/ws/chat?agent_id=agt_1')
    expect(result.current.sessionId).toBe('s1')
    expect(result.current.items.map((item) => item.text)).toEqual(['Hi', 'Hello'])
    expect(result.current.busy).toBe(false)
  })

  it('reconnects after a dropped connection, but not after the server refuses the agent', () => {
    const { result } = renderHook(() => useChatSocket('agt_1'))
    act(() => FakeSocket.all[0].onclose?.({ code: 1006 }))
    expect(result.current.status).toBe('reconnecting')

    act(() => vi.advanceTimersByTime(1_000))
    expect(FakeSocket.all).toHaveLength(2)

    act(() => FakeSocket.all[1].onclose?.({ code: 1008 }))
    act(() => vi.advanceTimersByTime(20_000))
    expect(result.current.status).toBe('closed')
    expect(FakeSocket.all).toHaveLength(2)
  })
})
