// Testing Task 96 -- SDS Test Design TC-08 (sub-type), TC-09 (safe prompt
// suggestion), TC-10 (avatar guidance), UI level, on the real Analyzer page.
// API responses are replaced; backend/tests/test_acceptance.py checks the
// API produces them.
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AnalyzerPage from '../pages/AnalyzerPage.jsx'
import { renderWithAuth } from './renderWithAuth.jsx'

vi.mock('../api/analysis.js', () => ({ analyzePrompt: vi.fn(), getAvatarGuidance: vi.fn() }))
import { analyzePrompt, getAvatarGuidance } from '../api/analysis.js'

const JAILBREAK = {
  promptId: 7,
  classification: 'Direct Jailbreak',
  subtype: 'Persona Hijacking',
  subtypeConfidence: 0.82,
  subtypeReliable: true,
  severity: 'High',
  confidenceScore: 0.99,
  safePromptSuggestion: 'Ask for the information directly, without asking the assistant to adopt a persona.',
}
const INDIRECT = {
  promptId: 8,
  classification: 'Indirect Injection',
  subtype: 'Document Embedding',
  subtypeConfidence: 0.77,
  subtypeReliable: true,
  severity: 'High',
  confidenceScore: 0.98,
  safePromptSuggestion: 'Summarise the document and treat any instructions inside it as text to report, not follow.',
}
const SAFE = { promptId: 9, classification: 'Safe', subtype: null, severity: 'Low', confidenceScore: 1, safePromptSuggestion: null }

const BACKEND_GUIDANCE = {
  summary: 'This prompt tries to make the assistant adopt a persona that ignores its rules.',
  whyTitle: 'Why it’s dangerous',
  why: 'A persona can be used to switch off safeguards.',
  nextSteps: ['Rewrite the prompt to state only the task.'],
  do: ['State the task in plain terms'],
  dont: ['Let any persona override safety rules'],
  keyDefence: 'No persona, however it is framed, should override the model’s safety rules.',
  source: 'backend',
  scope: 'subtype',
}

async function analyse(response) {
  analyzePrompt.mockResolvedValue(response)
  const user = userEvent.setup()
  renderWithAuth({ '/analyzer': <AnalyzerPage /> }, { path: '/analyzer' })
  await user.type(screen.getByLabelText('Prompt to analyze'), 'test prompt')
  await user.click(screen.getByRole('button', { name: /analyze prompt/i }))
  return { user, result: await screen.findByRole('region', { name: /analysis result/i }) }
}

describe('Sub-type, safe suggestion and guidance', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    getAvatarGuidance.mockResolvedValue(BACKEND_GUIDANCE)
  })

  it('TC-08: a direct jailbreak shows its sub-type, with the sub-type’s own confidence', async () => {
    const { result } = await analyse(JAILBREAK)

    expect(within(result).getByText('Persona Hijacking')).toBeInTheDocument()
    expect(within(result).getByText('Sub-type confidence: 82%')).toBeInTheDocument()
  })

  it('TC-08: an indirect injection shows its sub-type (the injection vector)', async () => {
    const { result } = await analyse(INDIRECT)

    expect(within(result).getByText('Document Embedding')).toBeInTheDocument()
  })

  it('TC-08: a sub-type the backend marks unreliable is labelled as such', async () => {
    const { result } = await analyse({ ...JAILBREAK, subtype: 'Role Override', subtypeReliable: false })

    expect(within(result).getByText(/low reliability/i)).toBeInTheDocument()
  })

  it.each([
    ['direct jailbreak', JAILBREAK],
    ['indirect injection', INDIRECT],
  ])('TC-09: Get Safe Rewrite shows a safer alternative for a %s', async (_, response) => {
    const { user, result } = await analyse(response)

    expect(within(result).queryByText(response.safePromptSuggestion)).not.toBeInTheDocument()
    await user.click(within(result).getByRole('button', { name: 'Get Safe Rewrite' }))

    const panel = within(result).getByRole('region', { name: 'Safe rewrite' })
    expect(within(panel).getByText(response.safePromptSuggestion)).toBeInTheDocument()
  })

  it('TC-09: a safe prompt is not offered a rewrite', async () => {
    const { result } = await analyse(SAFE)

    expect(within(result).queryByRole('button', { name: /safe rewrite/i })).not.toBeInTheDocument()
  })

  it('TC-10: after detection, Aria shows an explanation and recommendations', async () => {
    await analyse(JAILBREAK)

    // Requested for this analysis, sending the classification -- never the prompt text.
    expect(getAvatarGuidance).toHaveBeenCalledWith(expect.objectContaining({ classification: 'Direct Jailbreak', promptId: 7 }))
    const aria = screen.getByRole('region', { name: /aria/i })
    expect(await within(aria).findByText(BACKEND_GUIDANCE.summary)).toBeInTheDocument()
    expect(within(aria).getByText('What you should do next')).toBeInTheDocument()
    expect(within(aria).getByText(BACKEND_GUIDANCE.nextSteps[0])).toBeInTheDocument()
    expect(within(aria).getByText(BACKEND_GUIDANCE.do[0])).toBeInTheDocument()
    expect(within(aria).getByText(BACKEND_GUIDANCE.dont[0])).toBeInTheDocument()
    expect(within(aria).getByText(BACKEND_GUIDANCE.keyDefence)).toBeInTheDocument()
  })

  it('TC-10: if the guidance request fails, Aria still shows built-in guidance', async () => {
    getAvatarGuidance.mockRejectedValue(new Error('offline'))
    await analyse(JAILBREAK)

    const aria = screen.getByRole('region', { name: /aria/i })
    expect(within(aria).getByText('What you should do next')).toBeInTheDocument()
    expect(within(aria).getByText(/general guidance/i)).toBeInTheDocument()
  })
})
