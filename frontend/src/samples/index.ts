import type { NewAgent } from '@/types/api'
import sampleAgentPrompt from './sampleAgentPrompt.md?raw'
import sampleContact from './sampleContact.json'

/** The example agent that prefills the New agent form. Only an example: agents themselves live in the backend. */
export const SAMPLE_AGENT: NewAgent = {
  name: 'Maya, dental receptionist',
  system_prompt: sampleAgentPrompt.trim(),
  contact: sampleContact,
}
