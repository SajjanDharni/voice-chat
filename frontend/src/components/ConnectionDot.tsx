import type { ConnectionStatus } from '@/hooks/useChatSocket'

const LABELS: Record<ConnectionStatus, string> = {
  connecting: 'Connecting',
  open: 'Connected',
  reconnecting: 'Reconnecting',
  closed: 'Disconnected',
}

export const ConnectionDot = ({ status }: { status: ConnectionStatus }) => (
  <span className={`connection connection-${status}`}>
    <span className="dot" aria-hidden />
    {LABELS[status]}
  </span>
)
