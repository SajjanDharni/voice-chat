import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { SAMPLE_AGENT } from '@/samples'
import { parseContact } from '@/utils/contact'
import { NewAgentForm } from './NewAgentForm'

describe('parseContact', () => {
  it.each([
    ['{"name": "Ana"}', null],
    ['[1, 2]', 'The contact must be a JSON object: { ... }'],
    ['null', 'The contact must be a JSON object: { ... }'],
  ])('parses %s', (text, error) => {
    expect(parseContact(text).error).toBe(error)
  })

  it('explains invalid JSON', () => {
    expect(parseContact('{name: }').error).toMatch(/^Invalid JSON/)
  })
})

describe('NewAgentForm', () => {
  it('the sample contact is a JSON object', () => {
    expect(parseContact(JSON.stringify(SAMPLE_AGENT.contact)).error).toBeNull()
    expect(SAMPLE_AGENT.system_prompt.length).toBeGreaterThan(0)
  })

  it('creates an agent from the prefilled sample', async () => {
    const onCreate = vi.fn().mockResolvedValue(undefined)
    render(<NewAgentForm onCreate={onCreate} onPreview={vi.fn()} />)

    await userEvent.click(screen.getByRole('button', { name: 'Create' }))

    expect(onCreate).toHaveBeenCalledWith(SAMPLE_AGENT)
  })

  it('blocks Create while the contact JSON is invalid', async () => {
    render(<NewAgentForm onCreate={vi.fn()} onPreview={vi.fn()} />)
    const contact = screen.getByLabelText(/Contact JSON/)

    await userEvent.clear(contact)
    await userEvent.type(contact, 'not json')

    expect(screen.getByText(/Invalid JSON/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Create' })).toBeDisabled()
  })

  it('shows the preview from the backend', async () => {
    const onPreview = vi.fn().mockResolvedValue('FULL PROMPT')
    render(<NewAgentForm onCreate={vi.fn()} onPreview={onPreview} />)

    await userEvent.click(screen.getByRole('button', { name: 'Preview prompt' }))

    expect(await screen.findByText('FULL PROMPT')).toBeInTheDocument()
  })
})
