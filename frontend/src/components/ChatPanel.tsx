import { useCallback } from 'react'
import { AgentStatusLine } from '@/components/AgentStatusLine'
import { CallControls } from '@/components/CallControls'
import { Composer } from '@/components/Composer'
import { ConnectionDot } from '@/components/ConnectionDot'
import { MessageList } from '@/components/MessageList'
import { describeTool } from '@/hooks/chatItems'
import { useChatSocket } from '@/hooks/useChatSocket'
import { useVoiceCall } from '@/hooks/useVoiceCall'
import type { CallEvent } from '@/types/protocol'

interface Props {
  agentId: string
  onToolResult: () => void
  /** Starts a fresh conversation with the same agent (the parent remounts this panel). */
  onNewChat: () => void
}

/** The conversation with one agent. Mounted per agent and per chat, so switching agents or starting a new chat
 * opens a new session. */
export const ChatPanel = ({ agentId, onToolResult, onNewChat }: Props) => {
  const chat = useChatSocket(agentId, onToolResult)
  const { append } = chat
  const onCallEvent = useCallback(
    (event: CallEvent) => {
      if (event.type === 'transcript') {
        append(
          event.sender === 'contact'
            ? { kind: 'user', id: event.id, text: event.text, via: 'call' }
            : { kind: 'agent', id: event.id, text: event.text, via: 'call', done: true },
        )
      } else if (event.type === 'tool_result') {
        append({ kind: 'note', id: crypto.randomUUID(), ...describeTool(event.name, event.result) })
        onToolResult()
      } else if (event.type === 'error') {
        append({ kind: 'note', id: crypto.randomUUID(), text: event.message, tone: 'error' })
      }
    },
    [append, onToolResult],
  )
  const call = useVoiceCall(agentId, chat.sessionId, onCallEvent)
  return (
    <div className="chat-column">
      <div className="conversation-bar">
        <CallControls call={call} disabled={chat.status !== 'open'} />
        <button type="button" onClick={onNewChat}>
          New chat
        </button>
        <ConnectionDot status={chat.status} />
      </div>
      <section className="panel conversation">
        <MessageList items={chat.items} />
        <AgentStatusLine status={chat.agentStatus} />
        <Composer disabled={chat.status !== 'open'} busy={chat.busy} onSend={chat.send} onCancel={chat.cancel} />
      </section>
    </div>
  )
}
