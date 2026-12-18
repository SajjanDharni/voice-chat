export type Contact = Record<string, unknown>

export interface AgentSummary {
  id: string
  name: string
  contact_name: string
  created_at: string
}

export interface NewAgent {
  name: string
  system_prompt: string
  contact: Contact
}

export interface Agent extends NewAgent {
  id: string
  created_at: string
}

export interface Appointment {
  id: string
  agent_id: string
  contact_name: string
  date: string
  time: string
  reason: string
  created_at: string
}
