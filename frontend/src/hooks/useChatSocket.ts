import { useCallback, useEffect, useRef, useState } from 'react'
import { WS_URL } from '@/config'
import type { AgentStatus, ClientMessage, ServerMessage } from '@/types/protocol'
import { applyServerMessage, type ChatItem } from './chatItems'

export type ConnectionStatus = 'connecting' | 'open' | 'reconnecting' | 'closed'

const POLICY_VIOLATION = 1008
const MAX_BACKOFF_MS = 10_000
const PING_INTERVAL_MS = 25_000

export interface ChatSocket {
  status: ConnectionStatus
  sessionId: string | null
  items: ChatItem[]
  busy: boolean
  /** What the agent is doing for the reply in progress; null when idle. */
  agentStatus: AgentStatus | null
  send: (text: string) => void
  cancel: () => void
  append: (item: ChatItem) => void
}

/**
 * A chat with one agent over the WebSocket. Reconnects with backoff when the connection drops (a new session on
 * the server, so the agent starts fresh), and stops for good when the server closes it on purpose (unknown or
 * deleted agent). `onToolResult` runs after each tool call, e.g. to reload appointments. Mount it with a `key` per
 * agent, so switching agents starts a fresh chat.
 */
export const useChatSocket = (agentId: string, onToolResult?: () => void): ChatSocket => {
  const [status, setStatus] = useState<ConnectionStatus>('connecting')
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [items, setItems] = useState<ChatItem[]>([])
  const [pending, setPending] = useState<string | null>(null)
  const [agentStatus, setAgentStatus] = useState<AgentStatus | null>(null)
  const socketRef = useRef<WebSocket | null>(null)
  const toolResultRef = useRef(onToolResult)

  useEffect(() => {
    toolResultRef.current = onToolResult
  }, [onToolResult])

  useEffect(() => {
    let stopped = false
    let attempt = 0
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    let pingTimer: ReturnType<typeof setInterval> | undefined

    const connect = () => {
      setStatus(attempt === 0 ? 'connecting' : 'reconnecting')
      const socket = new WebSocket(`${WS_URL}/ws/chat?agent_id=${encodeURIComponent(agentId)}`)
      socketRef.current = socket
      socket.onopen = () => {
        attempt = 0
        setStatus('open')
        pingTimer = setInterval(() => socket.send(JSON.stringify({ type: 'ping' })), PING_INTERVAL_MS)
      }
      socket.onmessage = (event: MessageEvent<string>) => {
        const message = JSON.parse(event.data) as ServerMessage
        if (message.type === 'session') setSessionId(message.session_id)
        if (message.type === 'status') {
          setAgentStatus(
            message.state === 'using_tool' ? { state: 'using_tool', tool: message.tool ?? 'tool' } : { state: message.state },
          )
        }
        if (message.type === 'assistant_done') {
          setPending(null)
          setAgentStatus(null)
        }
        if (message.type === 'tool_result') toolResultRef.current?.()
        setItems((current) => applyServerMessage(current, message))
      }
      socket.onclose = (event: CloseEvent) => {
        clearInterval(pingTimer)
        setPending(null)
        setAgentStatus(null)
        if (stopped) return
        setSessionId(null)
        if (event.code === POLICY_VIOLATION) {
          setStatus('closed')
          return
        }
        attempt += 1
        setStatus('reconnecting')
        retryTimer = setTimeout(connect, Math.min(MAX_BACKOFF_MS, 500 * 2 ** attempt))
      }
    }

    connect()
    return () => {
      stopped = true
      clearTimeout(retryTimer)
      clearInterval(pingTimer)
      socketRef.current?.close()
      socketRef.current = null
    }
  }, [agentId])

  const transmit = useCallback((message: ClientMessage) => {
    const socket = socketRef.current
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message))
  }, [])

  const send = useCallback(
    (text: string) => {
      const id = crypto.randomUUID()
      setItems((current) => [...current, { kind: 'user', id, text, via: 'chat' }])
      setPending(id)
      setAgentStatus({ state: 'thinking' })
      transmit({ type: 'user_message', id, text })
    },
    [transmit],
  )

  const cancel = useCallback(() => transmit({ type: 'cancel' }), [transmit])
  const append = useCallback((item: ChatItem) => setItems((current) => [...current, item]), [])

  return { status, sessionId, items, busy: pending !== null, agentStatus, send, cancel, append }
}
