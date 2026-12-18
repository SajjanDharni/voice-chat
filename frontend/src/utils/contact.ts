import type { Contact } from '@/types/api'

type Parsed = { contact: Contact; error: null } | { contact: null; error: string }

/** The contact text area's JSON, or why it is not a JSON object. */
export const parseContact = (text: string): Parsed => {
  try {
    const value: unknown = JSON.parse(text)
    if (value === null || typeof value !== 'object' || Array.isArray(value)) {
      return { contact: null, error: 'The contact must be a JSON object: { ... }' }
    }
    return { contact: value as Contact, error: null }
  } catch (caught) {
    return { contact: null, error: `Invalid JSON: ${caught instanceof Error ? caught.message : 'cannot parse'}` }
  }
}

