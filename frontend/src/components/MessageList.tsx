import { useEffect, useRef } from 'react'
import type { ChatItem } from '@/hooks/chatItems'

/** The conversation: what you typed or said, the agent's replies as they stream, and notes such as bookings. */
export const MessageList = ({ items }: { items: ChatItem[] }) => {
  const endRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'end' })
  }, [items])

  if (!items.length) return <p className="muted empty">Say hello, or ask to book an appointment.</p>
  return (
    <ol className="messages" aria-live="polite">
      {items.map((item) =>
        item.kind === 'note' ? (
          <li key={item.id} className={`note note-${item.tone}`}>
            {item.text}
          </li>
        ) : (
          <li key={item.id} className={`bubble bubble-${item.kind}`}>
            {item.text}
            {item.kind === 'agent' && !item.done && <span className="cursor" aria-hidden />}
          </li>
        ),
      )}
      <div ref={endRef} />
    </ol>
  )
}
