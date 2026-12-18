import type { ServerMessage } from '@/types/protocol'

export type ChatItem =
  | { kind: 'user'; id: string; text: string; via: 'chat' | 'call' }
  | { kind: 'agent'; id: string; text: string; via: 'chat' | 'call'; done: boolean }
  | { kind: 'note'; id: string; text: string; tone: 'info' | 'error' }

const replyId = (replyTo: string): string => `reply-${replyTo}`

const describeTool = (name: string, result: Record<string, unknown>): { text: string; tone: 'info' | 'error' } => {
  if (name === 'schedule_appointment' && result.status === 'booked') {
    return { text: `Appointment booked: ${result.date} at ${String(result.time).slice(0, 5)} (${result.reason})`, tone: 'info' }
  }
  return { text: `${name}: ${String(result.message ?? result.status)}`, tone: 'error' }
}

/** Applies one server message to the chat's items. Pure, so it is easy to test. */
export const applyServerMessage = (items: ChatItem[], message: ServerMessage): ChatItem[] => {
  switch (message.type) {
    case 'assistant_delta': {
      const id = replyId(message.reply_to)
      const existing = items.find((item) => item.id === id)
      if (existing && existing.kind === 'agent') {
        return items.map((item) => (item.id === id ? { ...existing, text: existing.text + message.text } : item))
      }
      return [...items, { kind: 'agent', id, text: message.text, via: 'chat', done: false }]
    }
    case 'assistant_done':
      return items.map((item) =>
        item.kind === 'agent' && item.id === replyId(message.reply_to) ? { ...item, done: true } : item,
      )
    case 'tool_result': {
      const { text, tone } = describeTool(message.name, message.result)
      return [...items, { kind: 'note', id: `tool-${message.reply_to}-${items.length}`, text, tone }]
    }
    case 'error':
      return [...items, { kind: 'note', id: `error-${items.length}`, text: message.message, tone: 'error' }]
    default:
      return items
  }
}

export { describeTool }
