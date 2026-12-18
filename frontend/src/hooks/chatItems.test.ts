import { applyServerMessage, type ChatItem } from './chatItems'

describe('applyServerMessage', () => {
  it('joins streamed deltas into one agent reply and marks it done', () => {
    let items: ChatItem[] = [{ kind: 'user', id: 'm1', text: 'Hi', via: 'chat' }]
    items = applyServerMessage(items, { type: 'assistant_delta', reply_to: 'm1', text: 'Hello' })
    items = applyServerMessage(items, { type: 'assistant_delta', reply_to: 'm1', text: ' there' })
    items = applyServerMessage(items, { type: 'assistant_done', reply_to: 'm1', cancelled: false })

    expect(items).toHaveLength(2)
    expect(items[1]).toEqual({ kind: 'agent', id: 'reply-m1', text: 'Hello there', via: 'chat', done: true })
  })

  it('shows a booking as a note', () => {
    const items = applyServerMessage([], {
      type: 'tool_result',
      reply_to: 'm1',
      name: 'schedule_appointment',
      result: { status: 'booked', date: '2026-12-22', time: '14:00:00', reason: 'Cleaning' },
    })

    expect(items[0]).toMatchObject({ kind: 'note', tone: 'info', text: 'Appointment booked: 2026-12-22 at 14:00 (Cleaning)' })
  })

  it('shows a failed tool call and server errors as error notes', () => {
    let items = applyServerMessage([], {
      type: 'tool_result',
      reply_to: 'm1',
      name: 'schedule_appointment',
      result: { status: 'error', message: 'That date and time is in the past.' },
    })
    items = applyServerMessage(items, { type: 'error', message: 'The model is busy.', reply_to: null })

    expect(items.map((item) => item.kind === 'note' && item.tone)).toEqual(['error', 'error'])
  })
})
