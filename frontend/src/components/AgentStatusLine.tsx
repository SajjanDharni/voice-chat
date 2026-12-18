import type { AgentStatus } from '@/types/protocol'

const describe = (status: AgentStatus): string => {
  switch (status.state) {
    case 'thinking':
      return 'Thinking…'
    case 'using_tool':
      return `Using ${status.tool.replaceAll('_', ' ')}…`
    case 'writing':
      return 'Writing…'
  }
}

/** Shows what the agent is doing while it works on a reply. Renders nothing when idle. */
export const AgentStatusLine = ({ status }: { status: AgentStatus | null }) =>
  status ? (
    <p className="agent-status muted" role="status">
      {describe(status)}
    </p>
  ) : null
