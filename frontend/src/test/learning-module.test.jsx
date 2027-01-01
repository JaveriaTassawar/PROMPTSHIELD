// Learning Hub lessons and quizzes: the rules every lesson's text must keep,
// and the page as a student uses it.
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { DETECTION_CLASSES } from '../config/detection.js'
import { LESSONS } from '../content/lessons/index.js'
import LearningHubPage from '../pages/LearningHubPage.jsx'
import LearningModulePage from '../pages/LearningModulePage.jsx'
import { renderWithAuth } from './renderWithAuth.jsx'

vi.mock('../api/learning.js', () => ({
  fetchTutorials: vi.fn(),
  fetchLearningProgress: vi.fn(),
  saveModuleProgress: vi.fn(),
}))
import { fetchLearningProgress, fetchTutorials, saveModuleProgress } from '../api/learning.js'

const MODULE_IDS = ['safe-prompting', ...DETECTION_CLASSES.flatMap((c) => c.subtypes).map((name) => name.toLowerCase().replaceAll(' ', '-'))]
const words = (texts) => texts.join(' ').split(/\s+/).filter(Boolean).length

describe.each(Object.entries(LESSONS))('lesson text: %s', (id, lesson) => {
  it('belongs to an existing module', () => expect(MODULE_IDS).toContain(id))

  it('has a lesson of 300 to 500 words, 3 to 5 key points and real links', () => {
    const { sections, example, keyPoints, sources } = lesson
    const count = words([...sections.flatMap((s) => [...s.paragraphs, ...(s.list ?? [])]), ...example.why, ...example.safe])
    expect(count).toBeGreaterThanOrEqual(300)
    expect(count).toBeLessThanOrEqual(500)
    expect(example.prompt).toBeTruthy()
    expect(keyPoints.length).toBeGreaterThanOrEqual(3)
    expect(keyPoints.length).toBeLessThanOrEqual(5)
    expect(sources.length).toBeGreaterThan(0)
    for (const source of sources) expect(source.url).toMatch(/^https:\/\//)
  })

  it('has 5 questions of mixed levels, each with 4 options of similar length', () => {
    const { quiz } = lesson
    expect(quiz).toHaveLength(5)
    expect(new Set(quiz.map((q) => q.level))).toEqual(new Set(['Easy', 'Medium', 'Situation']))
    expect(new Set(quiz.map((q) => q.answer)).size).toBeGreaterThanOrEqual(3)
    for (const { options, answer, explanation } of quiz) {
      expect(new Set(options).size).toBe(4)
      expect(options[answer]).toBeTruthy()
      expect(explanation).toBeTruthy()
      const lengths = options.map((option) => option.length)
      expect(Math.max(...lengths) / Math.min(...lengths)).toBeLessThan(1.35)
    }
    // The right answer must not stand out as the longest one.
    expect(quiz.filter((q) => q.options.every((o, i) => i === q.answer || o.length < q.options[q.answer].length)).length).toBeLessThanOrEqual(2)
  })
})

describe('all quizzes together', () => {
  const all = Object.values(LESSONS).flatMap((lesson) => lesson.quiz)
  const plain = (text) => text.toLowerCase().replace(/[^a-z0-9 ]/g, '').split(' ').filter(Boolean)

  it('no question is repeated or nearly repeated', () => {
    all.forEach((a, i) =>
      all.slice(i + 1).forEach((b) => {
        const [x, y] = [new Set(plain(a.question)), new Set(plain(b.question))]
        const shared = [...x].filter((word) => y.has(word)).length
        expect(shared / (x.size + y.size - shared), `${a.question} / ${b.question}`).toBeLessThan(0.6)
      }),
    )
  })

  it('no answer option is used twice', () => {
    const options = all.flatMap((q) => q.options.map((option) => plain(option).join(' ')))
    expect(new Set(options).size).toBe(options.length)
  })

  it('the right answer is spread over the positions and is not usually the longest', () => {
    for (const position of [0, 1, 2, 3]) {
      expect(all.filter((q) => q.answer === position).length / all.length).toBeGreaterThanOrEqual(0.15)
      expect(all.filter((q) => q.answer === position).length / all.length).toBeLessThanOrEqual(0.35)
    }
    const longest = all.filter((q) => q.options.every((option) => option.length <= q.options[q.answer].length))
    expect(longest.length / all.length).toBeLessThanOrEqual(0.3)
  })
})

describe('lesson page', () => {
  const tutorial = (id, title) => ({
    id, title, category: 'Direct Jailbreak', categoryLabel: 'Direct Jailbreak',
    summary: `${title} summary`, practice: { label: 'Key defence', text: `${title} tip` }, xp: 100,
  })
  const ID = 'persona-hijacking'
  const { quiz } = LESSONS[ID]
  const routes = { '/learning': <LearningHubPage />, '/learning/:moduleId': <LearningModulePage /> }
  const open = async (path = `/learning/${ID}`) => {
    renderWithAuth(routes, { path })
    await screen.findByRole('heading', { level: 1 })
  }
  const answer = async (user, question, position) => {
    await user.click(screen.getByRole('radio', { name: question.options[position] }))
    await user.click(screen.getByRole('button', { name: 'Check answer' }))
  }
  const next = (user) => user.click(screen.getByRole('button', { name: /next question|see your score/i }))

  beforeEach(() => {
    vi.clearAllMocks()
    fetchTutorials.mockResolvedValue({ tutorials: [tutorial(ID, 'Persona Hijacking'), tutorial('future-module', 'Future Module')], total: 2, xpPerModule: 100 })
    fetchLearningProgress.mockResolvedValue({ modules: [{ module: ID, status: 'not_started' }], completed: 0, total: 2, xp: 0 })
    saveModuleProgress.mockResolvedValue({})
  })

  it('opens from its card, and records nothing', async () => {
    const user = userEvent.setup()
    renderWithAuth(routes, { path: '/learning' })
    const card = await screen.findByRole('article', { name: 'Persona Hijacking' })
    expect(within(screen.getByRole('article', { name: 'Future Module' })).queryByRole('link')).not.toBeInTheDocument()

    await user.click(within(card).getByRole('link', { name: /open lesson/i }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Persona Hijacking' })).toBeInTheDocument()
    expect(screen.getByText(LESSONS[ID].example.prompt)).toBeInTheDocument()
    for (const point of LESSONS[ID].keyPoints) expect(screen.getByText(point)).toBeInTheDocument()
    for (const { title, url } of LESSONS[ID].sources) {
      expect(screen.getByRole('link', { name: new RegExp(title.slice(0, 20)) })).toHaveAttribute('href', url)
    }
    expect(saveModuleProgress).not.toHaveBeenCalled()
  })

  it('explains each answer, gives the score and can be tried again', async () => {
    const user = userEvent.setup()
    await open()
    expect(screen.getByRole('button', { name: 'Check answer' })).toBeDisabled()
    expect(screen.queryByText(quiz[0].explanation)).not.toBeInTheDocument()

    await answer(user, quiz[0], (quiz[0].answer + 1) % 4) // wrong
    expect(screen.getByText('Not quite')).toBeInTheDocument()
    expect(screen.getByText('Your answer')).toBeInTheDocument()
    expect(screen.getByText('Correct answer').closest('label')).toHaveTextContent(quiz[0].options[quiz[0].answer])
    expect(screen.getByText(quiz[0].explanation)).toBeInTheDocument()
    await next(user)

    for (const question of quiz.slice(1)) {
      await answer(user, question, question.answer)
      expect(screen.getByText('Correct')).toBeInTheDocument()
      expect(screen.getByText(question.explanation)).toBeInTheDocument()
      await next(user)
    }

    expect(screen.getByRole('heading', { name: 'Your score: 4 out of 5' })).toHaveFocus()
    expect(saveModuleProgress).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(screen.getByRole('heading', { name: quiz[0].question })).toHaveFocus()
    for (const radio of screen.getAllByRole('radio')) expect(radio).not.toBeChecked()
    for (const question of quiz) {
      await answer(user, question, question.answer)
      await next(user)
    }
    expect(screen.getByRole('heading', { name: 'Your score: 5 out of 5' })).toBeInTheDocument()
  })

  it('works with the keyboard alone', async () => {
    const user = userEvent.setup()
    await open()
    screen.getAllByRole('radio')[0].focus()
    await user.keyboard(' {ArrowDown}')
    expect(screen.getByRole('radio', { name: quiz[0].options[1] })).toBeChecked()

    await user.keyboard('{Enter}')
    expect(screen.getByText(quiz[0].explanation).parentElement).toHaveFocus()
    expect(screen.getByText('Question 1 of 5')).toBeInTheDocument() // one Enter, one step

    await user.tab()
    expect(screen.getByRole('button', { name: 'Next question' })).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(screen.getByRole('heading', { name: quiz[1].question })).toHaveFocus()
  })

  it('"Mark as complete" saves to the account, as on the card', async () => {
    const user = userEvent.setup()
    await open()
    await user.click(screen.getByRole('button', { name: /mark as complete/i }))
    expect(saveModuleProgress).toHaveBeenCalledExactlyOnceWith(ID, 'completed')
    expect(screen.getByText('Completed')).toBeInTheDocument()
  })

  it.each([['future-module', 'This module has no lesson yet.'], ['constructor', 'This lesson doesn’t exist.']])('%s has no lesson to open', async (id, message) => {
    await open(`/learning/${id}`)
    expect(screen.getByText(message)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to Learning Hub' })).toHaveAttribute('href', '/learning')
  })
})
