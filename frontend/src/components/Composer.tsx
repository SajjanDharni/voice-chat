import { useState, type FormEvent } from 'react'

interface Props {
  disabled: boolean
  busy: boolean
  onSend: (text: string) => void
  onCancel: () => void
}

/** Type a message; while the agent is replying, Stop cancels the reply. */
export const Composer = ({ disabled, busy, onSend, onCancel }: Props) => {
  const [text, setText] = useState('')
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!text.trim() || busy) return
    onSend(text.trim())
    setText('')
  }
  return (
    <form className="composer" onSubmit={submit}>
      <input
        aria-label="Message"
        placeholder="Type a message"
        value={text}
        maxLength={4000}
        disabled={disabled}
        onChange={(event) => setText(event.target.value)}
      />
      {busy ? (
        <button type="button" onClick={onCancel}>
          Stop
        </button>
      ) : (
        <button type="submit" className="primary" disabled={disabled || !text.trim()}>
          Send
        </button>
      )}
    </form>
  )
}
