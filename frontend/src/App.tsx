import { useState } from 'react'
import { AgentPicker } from '@/components/AgentPicker'
import { AppointmentList } from '@/components/AppointmentList'
import { ChatPanel } from '@/components/ChatPanel'
import { NewAgentForm } from '@/components/NewAgentForm'
import { useAgents } from '@/hooks/useAgents'
import { useAppointments } from '@/hooks/useAppointments'
import type { NewAgent } from '@/types/api'

const App = () => {
  const { agents, loading, error, create, remove, preview } = useAgents()
  const [chosenId, setChosenId] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const [chatNumber, setChatNumber] = useState(0)
  const selectedId = agents.some((agent) => agent.id === chosenId) ? chosenId : (agents[0]?.id ?? null)
  const { appointments, refresh: refreshAppointments } = useAppointments(selectedId)

  const handleCreate = async (agent: NewAgent) => {
    const created = await create(agent)
    setChosenId(created.id)
    setCreating(false)
  }

  const showForm = creating || (!loading && !error && agents.length === 0)

  return (
    <div className="app">
      <header className="app-header">
        <h1>Voice Chat</h1>
        <AgentPicker
          agents={agents}
          selectedId={selectedId}
          onSelect={setChosenId}
          onNew={() => setCreating(true)}
          onDelete={(agentId) => void remove(agentId)}
        />
      </header>
      {error && <p className="banner">{error}</p>}
      <main className="app-main">
        {showForm ? (
          <NewAgentForm
            onCreate={handleCreate}
            onPreview={preview}
            onCancel={agents.length ? () => setCreating(false) : undefined}
          />
        ) : (
          selectedId && (
            <>
              <ChatPanel
                key={`${selectedId}-${chatNumber}`}
                agentId={selectedId}
                onToolResult={refreshAppointments}
                onNewChat={() => setChatNumber((number) => number + 1)}
              />
              <AppointmentList appointments={appointments} />
            </>
          )
        )}
      </main>
    </div>
  )
}

export default App
