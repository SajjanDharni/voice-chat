import { useCallback, useEffect, useState } from 'react'
import type { Agent, AgentSummary, NewAgent } from '@/types/api'
import { request } from './http'

export interface AgentsState {
  agents: AgentSummary[]
  loading: boolean
  error: string | null
  create: (agent: NewAgent) => Promise<Agent>
  remove: (agentId: string) => Promise<void>
  preview: (agent: NewAgent) => Promise<string>
}

/** The agents in the backend, and the calls that create, delete and preview them. */
export const useAgents = (): AgentsState => {
  const [agents, setAgents] = useState<AgentSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      setAgents(await request<AgentSummary[]>('/api/agents'))
      setError(null)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not load agents.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let current = true
    request<AgentSummary[]>('/api/agents')
      .then((loaded) => current && setAgents(loaded))
      .catch((caught: unknown) => current && setError(caught instanceof Error ? caught.message : 'Could not load agents.'))
      .finally(() => current && setLoading(false))
    return () => {
      current = false
    }
  }, [])

  const create = useCallback(
    async (agent: NewAgent) => {
      const created = await request<Agent>('/api/agents', { method: 'POST', body: JSON.stringify(agent) })
      await refresh()
      return created
    },
    [refresh],
  )

  const remove = useCallback(
    async (agentId: string) => {
      await request<void>(`/api/agents/${encodeURIComponent(agentId)}`, { method: 'DELETE' })
      await refresh()
    },
    [refresh],
  )

  const preview = useCallback(async (agent: NewAgent) => {
    const result = await request<{ system_prompt: string }>('/api/agents/preview', {
      method: 'POST',
      body: JSON.stringify(agent),
    })
    return result.system_prompt
  }, [])

  return { agents, loading, error, create, remove, preview }
}
