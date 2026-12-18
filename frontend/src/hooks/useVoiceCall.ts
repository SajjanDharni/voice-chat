import { useCallback, useEffect, useRef, useState } from 'react'
import { ICE_SERVERS } from '@/config'
import type { CallEvent, CallState } from '@/types/protocol'
import { request } from './http'

// A STUN server that answers slowly must not hold the call up: candidates found by then are enough.
const ICE_GATHERING_TIMEOUT_MS = 1500
// A call that has not connected by then is given up on.
const CONNECT_TIMEOUT_MS = 15000

export type CallStatus = 'idle' | 'connecting' | 'live' | 'ended'

export interface VoiceCall {
  status: CallStatus
  callState: CallState | null
  error: string | null
  start: () => Promise<void>
  hangUp: () => void
}

const waitForIceGathering = (peer: RTCPeerConnection): Promise<void> =>
  new Promise((resolve) => {
    if (peer.iceGatheringState === 'complete') return resolve()
    const done = () => {
      peer.removeEventListener('icegatheringstatechange', onChange)
      clearTimeout(timer)
      resolve()
    }
    const onChange = () => peer.iceGatheringState === 'complete' && done()
    const timer = setTimeout(done, ICE_GATHERING_TIMEOUT_MS)
    peer.addEventListener('icegatheringstatechange', onChange)
  })

/**
 * A voice call with an agent over WebRTC. `start` turns the microphone on and sends the backend an offer (with the
 * chat's session id, so the call continues the conversation); the agent's voice plays from the answer's audio track,
 * and what happens on the call arrives as `onEvent`s on the data channel.
 */
export const useVoiceCall = (
  agentId: string,
  sessionId: string | null,
  onEvent: (event: CallEvent) => void,
): VoiceCall => {
  const [status, setStatus] = useState<CallStatus>('idle')
  const [callState, setCallState] = useState<CallState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const peerRef = useRef<RTCPeerConnection | null>(null)
  const micRef = useRef<MediaStream | null>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const onEventRef = useRef(onEvent)

  useEffect(() => {
    onEventRef.current = onEvent
  }, [onEvent])

  const release = useCallback(() => {
    peerRef.current?.close()
    peerRef.current = null
    micRef.current?.getTracks().forEach((track) => track.stop())
    micRef.current = null
    if (audioRef.current) audioRef.current.srcObject = null
    setCallState(null)
  }, [])

  const hangUp = useCallback(() => {
    release()
    setStatus('ended')
  }, [release])

  useEffect(() => release, [release])

  const start = useCallback(async () => {
    setError(null)
    setStatus('connecting')
    try {
      const mic = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
      micRef.current = mic
      const peer = new RTCPeerConnection({ iceServers: ICE_SERVERS })
      peerRef.current = peer

      const channel = peer.createDataChannel('events')
      channel.onmessage = (message: MessageEvent<string>) => {
        const event = JSON.parse(message.data) as CallEvent
        if (event.type === 'state') setCallState(event.state)
        onEventRef.current(event)
      }
      peer.ontrack = (event) => {
        audioRef.current ??= new Audio()
        audioRef.current.autoplay = true
        audioRef.current.srcObject = event.streams[0] ?? new MediaStream([event.track])
      }
      const timeout = setTimeout(() => {
        if (peer.connectionState !== 'connected') {
          setError('The call could not connect.')
          hangUp()
        }
      }, CONNECT_TIMEOUT_MS)
      peer.onconnectionstatechange = () => {
        if (peer.connectionState === 'connected') {
          clearTimeout(timeout)
          setStatus('live')
        } else if (peer.connectionState === 'failed' || peer.connectionState === 'closed') {
          clearTimeout(timeout)
          if (peerRef.current === peer) hangUp()
        }
      }
      mic.getTracks().forEach((track) => peer.addTrack(track, mic))

      await peer.setLocalDescription(await peer.createOffer())
      await waitForIceGathering(peer)
      const offer = peer.localDescription
      if (!offer) throw new Error('Could not create a call offer.')
      const answer = await request<RTCSessionDescriptionInit>('/api/voice/offer', {
        method: 'POST',
        body: JSON.stringify({ sdp: offer.sdp, type: offer.type, agent_id: agentId, session_id: sessionId }),
      })
      await peer.setRemoteDescription({ sdp: answer.sdp, type: answer.type })
    } catch (caught) {
      const message =
        caught instanceof DOMException && caught.name === 'NotAllowedError'
          ? 'Microphone access was blocked.'
          : caught instanceof Error
            ? caught.message
            : 'The call failed.'
      setError(message)
      release()
      setStatus('idle')
    }
  }, [agentId, sessionId, hangUp, release])

  return { status, callState, error, start, hangUp }
}
