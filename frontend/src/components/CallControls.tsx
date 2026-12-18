import type { VoiceCall } from '@/hooks/useVoiceCall'

const STATE_LABELS = { listening: 'listening', hearing: 'hearing you', thinking: 'thinking', speaking: 'speaking' }

/** Call or hang up, and what the agent is doing on the call. */
export const CallControls = ({ call, disabled }: { call: VoiceCall; disabled: boolean }) => {
  const active = call.status === 'connecting' || call.status === 'live'
  return (
    <div className="call-controls">
      {active ? (
        <button type="button" className="danger" onClick={call.hangUp}>
          Hang up
        </button>
      ) : (
        <button type="button" className="primary" disabled={disabled} onClick={() => void call.start()}>
          Call
        </button>
      )}
      {call.status === 'connecting' && <span className="muted">connecting…</span>}
      {call.status === 'live' && call.callState && (
        <span className={`call-state call-state-${call.callState}`}>{STATE_LABELS[call.callState]}</span>
      )}
      {call.error && <span className="field-error">{call.error}</span>}
    </div>
  )
}
