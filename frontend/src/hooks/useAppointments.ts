import { useCallback, useEffect, useState } from 'react'
import type { Appointment } from '@/types/api'
import { request } from './http'

/** The selected agent's appointments, soonest first. `refresh` reloads them, e.g. after the agent books one. */
export const useAppointments = (agentId: string | null): { appointments: Appointment[]; refresh: () => void } => {
  const [appointments, setAppointments] = useState<Appointment[]>([])
  const [version, setVersion] = useState(0)

  useEffect(() => {
    if (!agentId) return
    let current = true
    request<Appointment[]>(`/api/appointments?agent_id=${encodeURIComponent(agentId)}`)
      .then((loaded) => current && setAppointments(loaded))
      .catch(() => current && setAppointments([]))
    return () => {
      current = false
    }
  }, [agentId, version])

  const refresh = useCallback(() => setVersion((value) => value + 1), [])
  return { appointments: agentId ? appointments : [], refresh }
}
