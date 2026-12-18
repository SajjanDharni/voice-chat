import { act, renderHook } from '@testing-library/react'
import { useVoiceCall } from './useVoiceCall'

class FakeChannel {
  onmessage: ((message: MessageEvent<string>) => void) | null = null
}

class FakePeer {
  static last: FakePeer
  iceGatheringState = 'complete'
  connectionState = 'new'
  localDescription: RTCSessionDescriptionInit | null = null
  remote: RTCSessionDescriptionInit | null = null
  channel = new FakeChannel()
  ontrack: unknown = null
  onconnectionstatechange: (() => void) | null = null
  addTrack = vi.fn()
  close = vi.fn()
  addEventListener = vi.fn()
  removeEventListener = vi.fn()
  constructor() {
    FakePeer.last = this
  }
  createDataChannel() {
    return this.channel
  }
  async createOffer() {
    return { type: 'offer', sdp: 'v=0 offer' }
  }
  async setLocalDescription(description: RTCSessionDescriptionInit) {
    this.localDescription = description
  }
  async setRemoteDescription(description: RTCSessionDescriptionInit) {
    this.remote = description
  }
}

describe('useVoiceCall', () => {
  const stop = vi.fn()
  beforeEach(() => {
    vi.stubGlobal('RTCPeerConnection', FakePeer)
    vi.stubGlobal('navigator', {
      mediaDevices: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }) },
    })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('offers the call for the agent and session, then forwards call events', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ sdp: 'v=0 answer', type: 'answer', session_id: 's1' }),
    })
    vi.stubGlobal('fetch', fetchMock)
    const onEvent = vi.fn()
    const { result } = renderHook(() => useVoiceCall('agt_1', 's1', onEvent))

    await act(() => result.current.start())

    const body = JSON.parse(fetchMock.mock.calls[0][1].body)
    expect(body).toEqual({ sdp: 'v=0 offer', type: 'offer', agent_id: 'agt_1', session_id: 's1' })
    expect(FakePeer.last.remote).toEqual({ sdp: 'v=0 answer', type: 'answer' })

    act(() => {
      FakePeer.last.channel.onmessage?.({ data: '{"type":"state","state":"speaking"}' } as MessageEvent<string>)
      FakePeer.last.connectionState = 'connected'
      FakePeer.last.onconnectionstatechange?.()
    })
    expect(result.current.callState).toBe('speaking')
    expect(result.current.status).toBe('live')
    expect(onEvent).toHaveBeenCalledWith({ type: 'state', state: 'speaking' })

    act(() => result.current.hangUp())
    expect(result.current.status).toBe('ended')
    expect(stop).toHaveBeenCalled()
  })

  it('explains a blocked microphone', async () => {
    vi.stubGlobal('navigator', {
      mediaDevices: { getUserMedia: vi.fn().mockRejectedValue(new DOMException('no', 'NotAllowedError')) },
    })
    const { result } = renderHook(() => useVoiceCall('agt_1', null, vi.fn()))

    await act(() => result.current.start())

    expect(result.current.error).toBe('Microphone access was blocked.')
    expect(result.current.status).toBe('idle')
  })
})
