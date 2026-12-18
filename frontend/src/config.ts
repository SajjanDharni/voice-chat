const DEFAULT_API_URL = 'http://localhost:8000'

/** The backend's base URL, from VITE_API_URL (never hard-coded elsewhere). */
export const API_URL: string = (import.meta.env.VITE_API_URL ?? DEFAULT_API_URL).replace(/\/$/, '')

/** The same backend as a WebSocket URL: ws:// for http, wss:// for https. */
export const WS_URL: string = API_URL.replace(/^http/, 'ws')

/** Public STUN server for WebRTC; empty for none. */
export const STUN_URL: string = import.meta.env.VITE_WEBRTC_STUN_URL ?? ''

/** ICE servers for calls: the public STUN server, plus the TURN relay Docker Compose runs (when set). */
export const ICE_SERVERS: RTCIceServer[] = [
  ...(STUN_URL ? [{ urls: STUN_URL }] : []),
  ...(import.meta.env.VITE_WEBRTC_TURN_URL
    ? [
        {
          urls: [
            `${import.meta.env.VITE_WEBRTC_TURN_URL}?transport=udp`,
            `${import.meta.env.VITE_WEBRTC_TURN_URL}?transport=tcp`,
          ],
          username: import.meta.env.VITE_WEBRTC_TURN_USERNAME ?? '',
          credential: import.meta.env.VITE_WEBRTC_TURN_PASSWORD ?? '',
        },
      ]
    : []),
]
