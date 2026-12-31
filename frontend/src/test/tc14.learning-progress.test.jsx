// Testing Task 98 -- SDS Test Design TC-14 (learning progress), UI level: the
// real Learning Hub shows exactly the completion the API reports, and a change
// is saved to the account. TC-13 and TC-15 are backend-side
// (backend/tests/test_acceptance.py, backend/scripts/tc15_load_test.py).
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import LearningHubPage from '../pages/LearningHubPage.jsx'
import { renderWithAuth } from './renderWithAuth.jsx'

vi.mock('../api/learning.js', () => ({
  fetchTutorials: vi.fn(),
  fetchLearningProgress: vi.fn(),
  saveModuleProgress: vi.fn(),
}))
import { fetchLearningProgress, fetchTutorials, saveModuleProgress } from '../api/learning.js'

const module = (id, title, category) => ({
  id, title, category, categoryLabel: category === 'Safe' ? 'Safe Prompting' : category,
  summary: `${title} summary`, practice: { label: 'Key defence', text: `${title} tip` }, xp: 100,
})
const TUTORIALS = [
  module('safe-prompting', 'Safe Prompting', 'Safe'),
  module('persona-hijacking', 'Persona Hijacking', 'Direct Jailbreak'),
  module('role-override', 'Role Override', 'Direct Jailbreak'),
  module('document-embedding', 'Document Embedding', 'Indirect Injection'),
]

describe('TC-14: learning progress', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    fetchTutorials.mockResolvedValue({ tutorials: TUTORIALS, total: 4, xpPerModule: 100 })
    fetchLearningProgress.mockResolvedValue({
      modules: [
        { module: 'safe-prompting', status: 'completed' },
        { module: 'persona-hijacking', status: 'completed' },
        { module: 'role-override', status: 'in_progress' },
        { module: 'document-embedding', status: 'not_started' },
      ],
      completed: 2, total: 4, xp: 200,
    })
    saveModuleProgress.mockResolvedValue({})
  })

  const card = (title) => screen.getByRole('article', { name: title })

  it('shows the completed modules and progress exactly as saved', async () => {
    renderWithAuth({ '/learning': <LearningHubPage /> }, { path: '/learning' })

    expect(await screen.findByRole('progressbar')).toHaveAttribute('aria-valuetext', '2 of 4 modules completed')
    expect(screen.getByText('200')).toBeInTheDocument() // XP
    expect(within(card('Safe Prompting')).getByText('Completed', { selector: 'span' })).toBeInTheDocument()
    expect(within(card('Persona Hijacking')).getByText('Completed', { selector: 'span' })).toBeInTheDocument()
    expect(within(card('Role Override')).queryByText('Completed', { selector: 'span' })).not.toBeInTheDocument()
  })

  it('completing a module saves it to the account and updates the progress', async () => {
    const user = userEvent.setup()
    renderWithAuth({ '/learning': <LearningHubPage /> }, { path: '/learning' })

    await user.click(within(await screen.findByRole('article', { name: 'Role Override' })).getByRole('button', { name: /mark as complete/i }))

    expect(saveModuleProgress).toHaveBeenCalledWith('role-override', 'completed')
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuetext', '3 of 4 modules completed')
    expect(screen.getByText('300')).toBeInTheDocument()
  })

  it('a new user sees Not started on every module, and Completed on none', async () => {
    fetchLearningProgress.mockResolvedValue({
      modules: TUTORIALS.map(({ id }) => ({ module: id, status: 'not_started' })), completed: 0, total: 4, xp: 0,
    })
    renderWithAuth({ '/learning': <LearningHubPage /> }, { path: '/learning' })

    expect(await screen.findAllByText('Not started')).toHaveLength(4)
    expect(screen.queryByText(/^completed$/i)).not.toBeInTheDocument()
    expect(saveModuleProgress).not.toHaveBeenCalled() // opening the page records nothing
  })

  it('shows no status, rather than a guess, when progress cannot be loaded', async () => {
    fetchLearningProgress.mockRejectedValue(new Error('offline'))
    renderWithAuth({ '/learning': <LearningHubPage /> }, { path: '/learning' })

    expect(await screen.findByText(/saved progress couldn’t be loaded/i)).toBeInTheDocument()
    expect(screen.queryByText(/^(not started|in progress|completed)$/i)).not.toBeInTheDocument()
  })
})
