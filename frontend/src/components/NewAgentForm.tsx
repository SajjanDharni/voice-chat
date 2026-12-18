import { useMemo, useState, type FormEvent } from 'react'
import { SAMPLE_AGENT } from '@/samples'
import type { NewAgent } from '@/types/api'
import { parseContact } from '@/utils/contact'

interface Props {
  onCreate: (agent: NewAgent) => Promise<void>
  onPreview: (agent: NewAgent) => Promise<string>
  onCancel?: () => void
}

/** Create an agent from a name, a system prompt and the contact JSON, prefilled with the sample. */
export const NewAgentForm = ({ onCreate, onPreview, onCancel }: Props) => {
  const [name, setName] = useState(SAMPLE_AGENT.name)
  const [prompt, setPrompt] = useState(SAMPLE_AGENT.system_prompt)
  const [contactText, setContactText] = useState(JSON.stringify(SAMPLE_AGENT.contact, null, 2))
  const [previewText, setPreviewText] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const parsed = useMemo(() => parseContact(contactText), [contactText])
  const draft = (): NewAgent | null =>
    parsed.contact ? { name: name.trim(), system_prompt: prompt.trim(), contact: parsed.contact } : null
  const complete = Boolean(name.trim() && prompt.trim() && parsed.contact)

  const togglePreview = async () => {
    if (previewText !== null) return setPreviewText(null)
    const agent = draft()
    if (!agent) return
    try {
      setPreviewText(await onPreview(agent))
      setError(null)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Preview failed.')
    }
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const agent = draft()
    if (!agent) return
    setSaving(true)
    try {
      await onCreate(agent)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not create the agent.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="panel new-agent" onSubmit={submit} aria-label="New agent">
      <h2>New agent</h2>
      <label className="field">
        <span>Name</span>
        <input value={name} maxLength={60} onChange={(event) => setName(event.target.value)} />
      </label>
      <label className="field">
        <span>System prompt</span>
        <textarea rows={5} maxLength={8000} value={prompt} onChange={(event) => setPrompt(event.target.value)} />
      </label>
      <label className="field">
        <span>Contact JSON (added to the system prompt)</span>
        <textarea
          rows={10}
          className="mono"
          spellCheck={false}
          value={contactText}
          aria-invalid={parsed.error !== null}
          onChange={(event) => setContactText(event.target.value)}
        />
        {parsed.error && <span className="field-error">{parsed.error}</span>}
      </label>
      {previewText !== null && <pre className="preview mono">{previewText}</pre>}
      {error && <p className="field-error">{error}</p>}
      <div className="actions">
        <button type="button" onClick={togglePreview} disabled={!complete}>
          {previewText === null ? 'Preview prompt' : 'Hide preview'}
        </button>
        {onCancel && (
          <button type="button" onClick={onCancel}>
            Cancel
          </button>
        )}
        <button type="submit" className="primary" disabled={!complete || saving}>
          {saving ? 'Creating…' : 'Create'}
        </button>
      </div>
    </form>
  )
}
