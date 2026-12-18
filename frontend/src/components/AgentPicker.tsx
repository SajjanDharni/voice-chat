import type { AgentSummary } from '@/types/api'

interface Props {
  agents: AgentSummary[]
  selectedId: string | null
  onSelect: (agentId: string) => void
  onNew: () => void
  onDelete: (agentId: string) => void
}

/** Choose the agent to chat with or call, start a new one, or delete the selected one. */
export const AgentPicker = ({ agents, selectedId, onSelect, onNew, onDelete }: Props) => {
  const selected = agents.find((agent) => agent.id === selectedId)
  return (
    <div className="agent-picker">
      <label className="field-inline">
        <span>Agent</span>
        <select value={selectedId ?? ''} onChange={(event) => onSelect(event.target.value)} disabled={!agents.length}>
          {agents.map((agent) => (
            <option key={agent.id} value={agent.id}>
              {agent.name}
            </option>
          ))}
        </select>
      </label>
      <button type="button" onClick={onNew}>
        New agent
      </button>
      <button
        type="button"
        className="danger"
        disabled={!selected}
        onClick={() => selected && window.confirm(`Delete ${selected.name} and its appointments?`) && onDelete(selected.id)}
      >
        Delete
      </button>
      {selected && <span className="muted">talking to {selected.contact_name}</span>}
    </div>
  )
}
