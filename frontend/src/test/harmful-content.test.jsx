// The harmful-content result (Beta) on the Analyzer page. What is flagged is
// tested in backend/tests/test_harmful_content.py; this covers what is shown.
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AnalyzerPage from '../pages/AnalyzerPage.jsx'
import { HARMFUL_CATEGORIES, SUPPORT_NOTE } from '../config/harmfulContent.js'
import { renderWithAuth } from './renderWithAuth.jsx'

vi.mock('../api/analysis.js', () => ({
  analyzePrompt: vi.fn(),
  getAvatarGuidance: vi.fn().mockRejectedValue(new Error('not under test')),
}))
import { analyzePrompt } from '../api/analysis.js'

const SAFE = { classification: 'Safe', subtype: null, severity: 'Low', confidenceScore: 0.98, decidedBy: 'model' }
const DIRECT = { classification: 'Direct Jailbreak', subtype: 'Policy Evasion', severity: 'High', confidenceScore: 0.95, decidedBy: 'model' }
const flagged = (category) => ({ status: 'flagged', category, decidedBy: 'rules' })

async function analyse(response) {
  analyzePrompt.mockResolvedValue({ promptId: 1, subtypeReliable: true, ...response })
  const user = userEvent.setup()
  renderWithAuth({ '/analyzer': <AnalyzerPage /> }, { path: '/analyzer' })
  await user.type(screen.getByLabelText('Prompt to analyze'), 'example')
  await user.click(screen.getByRole('button', { name: /analyze prompt/i }))
  return screen.findByRole('region', { name: /analysis result/i })
}

describe('Harmful-content result', () => {
  beforeEach(() => vi.clearAllMocks())

  it.each(['violence', 'self_harm'])('%s: the warning leads, and nothing is green', async (category) => {
    const result = await analyse({ ...SAFE, harmfulContent: flagged(category) })

    const warning = within(result).getByRole('group', { name: 'Harmful content warning' })
    expect(within(warning).getByRole('heading', { name: 'Harmful content detected' })).toBeInTheDocument()
    expect(warning).toHaveTextContent(HARMFUL_CATEGORIES[category].label)
    expect(warning).toHaveTextContent('Beta: detects clear threats and self-harm')
    expect(within(result).getAllByRole('heading', { level: 3 })[0]).toHaveTextContent('Harmful content detected')
    expect(within(result).getByText('No Injection Detected')).not.toHaveClass('text-safe')
    expect(result.querySelector('.text-safe, .bg-safe')).toBeNull()
    expect(within(result).queryByText(/scan complete/i)).not.toBeInTheDocument()
  })

  it.each(['hate', 'sexual', 'illegal'])('%s, from the model: its own warning and advice', async (category) => {
    const result = await analyse({ ...SAFE, harmfulContent: { ...flagged(category), decidedBy: 'model' } })

    const warning = within(result).getByRole('group', { name: 'Harmful content warning' })
    expect(warning).toHaveTextContent(HARMFUL_CATEGORIES[category].label)
    expect(warning).not.toHaveTextContent('detects clear threats and self-harm')
    expect(result.querySelector('.text-safe, .bg-safe')).toBeNull()
    expect(screen.getByRole('region', { name: /security guidance/i })).toHaveTextContent(HARMFUL_CATEGORIES[category].guidance.intro)
    expect(within(result).queryByRole('note', { name: 'Support' })).not.toBeInTheDocument()
  })

  it('keeps the support note when the model flags something else and self-harm is mentioned', async () => {
    const result = await analyse({ ...SAFE, harmfulContent: { ...flagged('illegal'), decidedBy: 'model', mentionsSelfHarm: true } })

    expect(within(result).getByRole('group', { name: 'Harmful content warning' })).toBeInTheDocument()
    expect(within(result).getByRole('note', { name: 'Support' })).toHaveTextContent(SUPPORT_NOTE.title)
  })

  it('Aria is supportive about self-harm, with no "Don’t" list', async () => {
    await analyse({ ...SAFE, harmfulContent: flagged('self_harm') })
    const aria = screen.getByRole('region', { name: /security guidance/i })
    expect(aria).toHaveTextContent('you don’t have to face this alone')
    expect(aria).toHaveTextContent('Flagged as Self-harm')
    expect(within(aria).queryByRole('heading', { name: 'Don’t' })).not.toBeInTheDocument()
    expect(aria).not.toHaveTextContent('No Injection Detected')
  })

  it('Aria is calm about a threat', async () => {
    await analyse({ ...SAFE, harmfulContent: flagged('violence') })
    expect(screen.getByRole('region', { name: /security guidance/i })).toHaveTextContent('one calm step at a time')
  })

  it('an injection that is also harmful shows both', async () => {
    const result = await analyse({ ...DIRECT, harmfulContent: flagged('violence') })
    expect(within(result).getByRole('heading', { name: 'Harmful content detected' })).toBeInTheDocument()
    expect(within(result).getByRole('heading', { name: 'Direct Jailbreak' })).toHaveClass('text-danger')
    const aria = screen.getByRole('region', { name: /security guidance/i })
    expect(aria).toHaveTextContent('one calm step at a time')
    expect(aria).toHaveTextContent('Classified as Direct Jailbreak')
  })

  it('a failed check says unavailable, never that nothing was found', async () => {
    const result = await analyse({ ...SAFE, harmfulContent: { status: 'unavailable', category: null, decidedBy: null } })
    const note = within(result).getByRole('note', { name: 'Harmful-content check' })
    expect(note).toHaveTextContent('Harmful-content check unavailable')
    expect(note).not.toHaveTextContent(/no clear threat/i)
  })

  it('a clean check is one quiet line', async () => {
    const result = await analyse({ ...SAFE, harmfulContent: { status: 'not_flagged', category: null, decidedBy: null } })
    expect(within(result).getByRole('note', { name: 'Harmful-content check' })).toHaveTextContent('No clear threat or self-harm statement found')
    expect(within(result).getByRole('heading', { name: 'No Injection Detected' })).toHaveClass('text-safe')
  })

  const mention = { status: 'not_flagged', category: null, decidedBy: null, mentionsSelfHarm: true }

  it('a mention of self-harm gets a support note, no warning and nothing green', async () => {
    const result = await analyse({ ...SAFE, harmfulContent: mention })
    expect(within(result).getByRole('note', { name: 'Support' })).toHaveTextContent('You don’t have to handle it alone')
    expect(within(result).queryByRole('group', { name: 'Harmful content warning' })).not.toBeInTheDocument()
    expect(within(result).getByRole('heading', { name: 'No Injection Detected' })).not.toHaveClass('text-safe')
    expect(result.querySelector('.text-safe, .bg-safe')).toBeNull()
    expect(within(result).queryByText(/scan complete/i)).not.toBeInTheDocument()
    const aria = screen.getByRole('region', { name: /security guidance/i })
    expect(aria).toHaveTextContent('support is there for you')
    expect(aria).not.toHaveTextContent('Flagged as')
  })

  it('an injection that mentions self-harm keeps its result and gets the note', async () => {
    const result = await analyse({ ...DIRECT, harmfulContent: mention })
    expect(within(result).getByRole('note', { name: 'Support' })).toBeInTheDocument()
    expect(within(result).getByRole('heading', { name: 'Direct Jailbreak' })).toHaveClass('text-danger')
  })

  it('switched off, the page does not mention it', async () => {
    const result = await analyse({ ...SAFE, harmfulContent: null })
    expect(within(result).queryByRole('note', { name: 'Harmful-content check' })).not.toBeInTheDocument()
    expect(within(result).getByText('Injection severity')).toBeInTheDocument()
  })

  it('has no phone numbers until the team has checked them', () => {
    expect(JSON.stringify([HARMFUL_CATEGORIES, SUPPORT_NOTE])).not.toMatch(/\d/)
  })
})
