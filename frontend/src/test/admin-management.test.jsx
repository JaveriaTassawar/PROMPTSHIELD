// Admin panel: access, accounts, account actions, health and password reset.
// Real pages, with API responses replaced. The API side is in
// backend/tests/test_admin_management.py.
import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AdminPage from '../pages/AdminPage.jsx'
import LoginPage from '../pages/LoginPage.jsx'
import ResetPasswordPage from '../pages/ResetPasswordPage.jsx'
import { buildActivitySeries } from '../utils/activitySeries.js'
import { parseApiDate } from '../utils/dates.js'
import { renderWithAuth } from './renderWithAuth.jsx'

vi.mock('../api/admin.js')
vi.mock('../api/health.js')
vi.mock('../api/auth.js')
import * as adminApi from '../api/admin.js'
import { resetPassword } from '../api/auth.js'
import { fetchHealth } from '../api/health.js'

const BOSS = { user_id: 1, user_name: 'Boss', email: 'boss@x.pk', role: 'admin', is_active: true, created_at: '2026-12-01T10:00:00' }
const SARA = { user_id: 2, user_name: 'Sara', email: 'sara@x.pk', role: 'student', is_active: true, created_at: '2026-12-02T10:00:00' }
const COUNTS = { promptsSubmitted: 4, attacksDetected: 1, simulationsStarted: 0, modulesCompleted: 2, lastPromptAt: null, lastSeenAt: null, recentAnalyses: [], isLastActiveAdmin: false }
const OVERVIEW = {
  generatedAt: '2026-12-03T10:00:00Z',
  users: { total: 23, deactivated: 2, newLast24h: 1, activeNow: 4, activeAdmins: 2, byRole: { admin: 2, student: 21 } },
  last24h: { prompts: 9, previousPrompts: 4, attacks: 3, previousAttacks: 5, critical: 0, notAnalysed: 0 },
  series: [],
  events: [{ key: 'prompt-1', kind: 'prompt', at: '2026-12-03T09:58:00Z', actor: 'Sara', classification: 'Direct Jailbreak', severity: 'High', subtype: 'Persona Hijacking' }],
}
const HEALTHY = { status: 'ok', database: 'sqlite', database_available: true, model_configured: true, model_available: true }
const refusal = (status, detail) => ({ response: { status, data: { detail } } })

const openPanel = (auth = {}, tab = 'overview') =>
  renderWithAuth({ '/admin': <AdminPage />, '/dashboard': <p>Dashboard</p> }, { path: `/admin?tab=${tab}`, auth: { user: BOSS, ...auth } })

async function openAccount(user, name = 'Sara') {
  openPanel({}, 'users')
  await user.click(await screen.findByRole('button', { name: `Manage ${name}` }))
  await screen.findByText('Prompts submitted')
  return within(screen.getByRole('dialog'))
}

beforeEach(() => {
  vi.resetAllMocks()
  adminApi.fetchAdminUsersPage.mockResolvedValue({ users: [SARA, BOSS], total: 23, hasMore: true })
  adminApi.fetchAdminUser.mockImplementation(async (id) => ({ ...(id === 1 ? BOSS : SARA), ...COUNTS }))
  adminApi.fetchAuditLog.mockResolvedValue({
    entries: [{ audit_id: 1, created_at: '2026-12-03T10:00:00Z', actor_email: 'boss@x.pk', action: 'role_changed', target_email: 'old@x.pk', detail: 'student to developer' }],
    total: 1,
  })
  adminApi.fetchAdminOverview.mockResolvedValue(OVERVIEW)
  adminApi.fetchAdminAnalytics.mockResolvedValue({ totalUsers: 2, activeUsers: 2 })
  fetchHealth.mockResolvedValue(HEALTHY)
})

describe('Admin access', () => {
  it.each([
    ['admin', undefined, 'Admin home'],
    ['student', undefined, 'Dashboard'],
    ['student', '/admin', 'Dashboard'],
    ['admin', '/analytics', 'Analytics'],
  ])('a %s who came from %s lands on %s', async (role, from, landing) => {
    const user = userEvent.setup()
    renderWithAuth(
      { '/login': <LoginPage />, '/admin': <p>Admin home</p>, '/dashboard': <p>Dashboard</p>, '/analytics': <p>Analytics</p> },
      { path: { pathname: '/login', state: { from } }, auth: { login: async () => ({ role }) } },
    )
    await user.type(screen.getByLabelText('Email Address'), 'a@x.pk')
    await user.type(screen.getByLabelText('Password'), 'a-strong-password')
    await user.click(screen.getByRole('button', { name: 'Sign In' }))
    expect(await screen.findByText(landing)).toBeInTheDocument()
  })

  it.each(['student', 'developer', 'researcher', 'organization'])('a %s is denied and nothing is requested', async (role) => {
    openPanel({ user: { ...SARA, role } })
    expect(await screen.findByText('Admin access required')).toBeInTheDocument()
    expect(adminApi.fetchAdminUsersPage).not.toHaveBeenCalled()
    expect(adminApi.fetchAdminOverview).not.toHaveBeenCalled()
  })

  it.each([['overview', 'fetchAdminOverview'], ['users', 'fetchAdminUsersPage'], ['audit', 'fetchAuditLog']])('losing the role while on %s shows access denied', async (tab, call) => {
    adminApi[call].mockRejectedValue(refusal(403, 'No'))
    const refreshUser = vi.fn()
    openPanel({ refreshUser }, tab)
    expect(await screen.findByText('Admin access required')).toBeInTheDocument()
    expect(refreshUser).toHaveBeenCalled()
    expect(screen.queryByRole('navigation', { name: 'Admin sections' })).not.toBeInTheDocument()
  })
})

describe('Registered users', () => {
  it('shows name, email, role, status and registration date', async () => {
    openPanel({}, 'users')
    const row = within((await screen.findByText('sara@x.pk')).closest('tr'))
    expect(row.getByRole('rowheader')).toHaveTextContent('Sara')
    for (const text of ['student', 'Active', '2 Dec 2026']) expect(row.getByText(text)).toBeInTheDocument()
  })

  it('searches, filters and pages on the server', async () => {
    const user = userEvent.setup()
    openPanel({}, 'users')
    await screen.findByText('1–10 of 23')

    await user.click(within(screen.getByRole('navigation', { name: 'User pages' })).getByRole('button', { name: 'Next' }))
    expect(adminApi.fetchAdminUsersPage).toHaveBeenLastCalledWith(expect.objectContaining({ offset: 10 }))
    await screen.findByText('11–20 of 23')

    // Any new search or filter goes back to the first page.
    await user.selectOptions(screen.getByLabelText('Role'), 'developer')
    await user.selectOptions(screen.getByLabelText('Status'), 'inactive')
    await user.type(screen.getByLabelText('Search'), 'sara')
    await waitFor(() =>
      expect(adminApi.fetchAdminUsersPage).toHaveBeenLastCalledWith({ limit: 10, offset: 0, search: 'sara', role: 'developer', status: 'inactive', sort: 'newest' }),
    )
  })

  it('says why the list could not be loaded', async () => {
    adminApi.fetchAdminUsersPage.mockRejectedValue(new Error('Network Error'))
    openPanel({}, 'users')
    expect(await screen.findByText(/Could not reach the server/)).toBeInTheDocument()
  })
})

describe('Account actions', () => {
  it('changes a role and reloads the list', async () => {
    adminApi.updateUserRole.mockResolvedValue({ ...SARA, role: 'developer' })
    const user = userEvent.setup()
    const dialog = await openAccount(user)
    const lists = adminApi.fetchAdminUsersPage.mock.calls.length

    await user.selectOptions(dialog.getByLabelText('New role'), 'developer')
    await user.click(dialog.getByRole('button', { name: 'Save role' }))

    expect(adminApi.updateUserRole).toHaveBeenCalledWith(2, 'developer')
    expect(await dialog.findByText('Role changed to developer.')).toBeInTheDocument()
    expect(adminApi.fetchAdminUsersPage.mock.calls.length).toBe(lists + 1)
  })

  it('asks before deactivating', async () => {
    adminApi.updateUserStatus.mockResolvedValue({ ...SARA, is_active: false })
    const user = userEvent.setup()
    const dialog = await openAccount(user)

    await user.click(dialog.getByRole('button', { name: 'Deactivate account' }))
    expect(adminApi.updateUserStatus).not.toHaveBeenCalled()
    await user.click(dialog.getByRole('button', { name: 'Deactivate now' }))

    expect(adminApi.updateUserStatus).toHaveBeenCalledWith(2, false)
    expect(await dialog.findByRole('button', { name: 'Reactivate account' })).toBeInTheDocument()
    expect(dialog.getByRole('button', { name: 'Create reset link' })).toBeDisabled()
  })

  it('deletes only after the email is typed', async () => {
    adminApi.deleteUser.mockResolvedValue({ detail: 'Account deleted.' })
    const user = userEvent.setup()
    const dialog = await openAccount(user)

    await user.click(dialog.getByRole('button', { name: 'Delete account' }))
    const confirm = dialog.getByRole('button', { name: 'Delete permanently' })
    expect(confirm).toBeDisabled()
    await user.type(dialog.getByLabelText('Type sara@x.pk to confirm'), 'sara@x.pk')
    await user.click(confirm)

    expect(adminApi.deleteUser).toHaveBeenCalledWith(2, 'sara@x.pk')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('shows the reset link once, with the token kept out of server logs', async () => {
    adminApi.issuePasswordReset.mockResolvedValue({ token: 'one-time', expires_in_minutes: 30 })
    const user = userEvent.setup()
    const dialog = await openAccount(user)

    await user.click(dialog.getByRole('button', { name: 'Create reset link' }))

    expect(await dialog.findByLabelText('Reset link')).toHaveValue(`${window.location.origin}/reset-password#token=one-time`)
  })

  it('shows the server’s reason when a change is refused', async () => {
    adminApi.updateUserRole.mockRejectedValue(refusal(409, 'This is the last active admin account.'))
    const user = userEvent.setup()
    const dialog = await openAccount(user)

    await user.selectOptions(dialog.getByLabelText('New role'), 'developer')
    await user.click(dialog.getByRole('button', { name: 'Save role' }))

    expect(await dialog.findByText('This is the last active admin account.')).toBeInTheDocument()
  })

  it('offers no actions on your own account', async () => {
    const dialog = await openAccount(userEvent.setup(), 'Boss')
    expect(dialog.getByText(/Another admin has to change/)).toBeInTheDocument()
    expect(dialog.queryByRole('button', { name: /delete|deactivate|save role|reset/i })).not.toBeInTheDocument()
  })
})

describe('Live overview', () => {
  const EMPTY = { ...OVERVIEW, events: [], last24h: { prompts: 0, previousPrompts: 0, attacks: 0, previousAttacks: 0, critical: 0, notAnalysed: 0 } }

  it('greets the admin by name and shows the live figures', async () => {
    openPanel()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/^Good (morning|afternoon|evening), Boss$/)
    expect(await screen.findByText('5 more than the 24 hours before')).toBeInTheDocument()
    expect(screen.getByText('2 fewer than the 24 hours before')).toBeInTheDocument()
    expect(screen.getByText('Direct Jailbreak from Sara')).toBeInTheDocument()
    expect(screen.getByText('2 min ago')).toBeInTheDocument()
  })

  it('shows zeros and says so when nothing has happened', async () => {
    adminApi.fetchAdminOverview.mockResolvedValue(EMPTY)
    openPanel()
    expect(await screen.findByText(/No prompts were analysed in this period/)).toBeInTheDocument()
    expect(screen.getByText('No activity yet.')).toBeInTheDocument()
  })

  it('lists what needs attention', async () => {
    adminApi.fetchAdminOverview.mockResolvedValue({ ...OVERVIEW, users: { ...OVERVIEW.users, activeAdmins: 1 }, last24h: { ...OVERVIEW.last24h, critical: 2 } })
    fetchHealth.mockResolvedValue({ ...HEALTHY, model_available: false })
    openPanel()
    const list = within(await screen.findByRole('region', { name: 'Needs attention' }))
    expect(await list.findByText(/detection model is offline/)).toBeInTheDocument()
    expect(list.getByText('2 critical attacks in the last 24 hours.')).toBeInTheDocument()
    expect(list.getByText(/only one active admin/)).toBeInTheDocument()
  })

  it('updates by itself, marks new events, and keeps the last data if a refresh fails', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      openPanel()
      await screen.findByText('Direct Jailbreak from Sara')
      expect(screen.queryByText('New')).not.toBeInTheDocument()

      const joined = { key: 'joined-9', kind: 'joined', at: '2026-12-03T10:00:00Z', actor: 'Ali', detail: 'student' }
      adminApi.fetchAdminOverview.mockResolvedValue({ ...OVERVIEW, events: [joined, ...OVERVIEW.events] })
      await act(() => vi.advanceTimersByTimeAsync(5000))
      expect(screen.getByText('Ali joined')).toHaveTextContent('New')

      adminApi.fetchAdminOverview.mockRejectedValue(new Error('Network Error'))
      await act(() => vi.advanceTimersByTimeAsync(5000))
      expect(screen.getByText(/Reconnecting. Last update/)).toBeInTheDocument()
      expect(screen.getByText('Ali joined')).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  it('puts hours in local time and keeps quiet ones as zeros', () => {
    const now = new Date(2026, 11, 3, 15, 20)
    const at = (d, h) => ({ hour: new Date(2026, 11, d, h).toISOString(), safe: 1, directJailbreak: 2, indirectInjection: 0 })

    const day = buildActivitySeries([at(3, 15), at(1, 0)], '24h', now)
    expect(day).toHaveLength(24)
    expect(day.at(-1)).toMatchObject({ label: '15:00', safe: 1, directJailbreak: 2 })
    expect(day.slice(0, -1).every((row) => row.safe === 0)).toBe(true)

    const week = buildActivitySeries([at(3, 0), at(3, 14), at(2, 23)], '7d', now)
    expect(week.slice(-2).map((row) => row.safe)).toEqual([1, 2])
  })
})

describe('System health', () => {
  const cases = [
    ['everything up', HEALTHY, ['Available', 'Available', 'Available']],
    ['no model set', { ...HEALTHY, model_configured: false, model_available: false }, ['Available', 'Available', 'Not configured']],
    ['model files missing', { ...HEALTHY, model_available: false }, ['Available', 'Available', 'Unavailable']],
    ['database down', { ...HEALTHY, database_available: false }, ['Available', 'Unavailable', 'Available']],
    ['backend down', null, ['Unreachable', 'Unknown', 'Unknown']],
  ]
  it.each(cases)('%s', async (_, health, [backend, database, model]) => {
    if (health) fetchHealth.mockResolvedValue(health)
    else fetchHealth.mockRejectedValue(new Error('Network Error'))
    openPanel()
    expect(await screen.findByLabelText(`Backend API: ${backend}`)).toBeInTheDocument()
    expect(screen.getByLabelText(`Database: ${database}`)).toBeInTheDocument()
    expect(screen.getByLabelText(`Detection model: ${model}`)).toBeInTheDocument()
  })
})

describe('Reset password page', () => {
  const open = (hash) => renderWithAuth({ '/reset-password': <ResetPasswordPage /> }, { path: `/reset-password${hash}` })

  it('checks the password, then sends it with the token', async () => {
    resetPassword.mockResolvedValue({})
    const user = userEvent.setup()
    open('#token=one-time')

    await user.type(screen.getByLabelText('New password'), 'new-password-1')
    await user.type(screen.getByLabelText('Repeat new password'), 'different')
    await user.click(screen.getByRole('button', { name: 'Set new password' }))
    expect(resetPassword).not.toHaveBeenCalled()

    await user.clear(screen.getByLabelText('Repeat new password'))
    await user.type(screen.getByLabelText('Repeat new password'), 'new-password-1')
    await user.click(screen.getByRole('button', { name: 'Set new password' }))

    expect(resetPassword).toHaveBeenCalledWith({ token: 'one-time', password: 'new-password-1' })
    expect(await screen.findByText(/Your password has been changed/)).toBeInTheDocument()
  })

  it('explains a link with no token', () => {
    open('')
    expect(screen.getByText(/This reset link is incomplete/)).toBeInTheDocument()
  })
})

it('reads the API’s unmarked times as UTC', () => {
  expect(parseApiDate('2026-12-01T10:00:00').toISOString()).toBe('2026-12-01T10:00:00.000Z')
  expect(parseApiDate('2026-12-01T10:00:00+05:00').toISOString()).toBe('2026-12-01T05:00:00.000Z')
  expect(parseApiDate('nonsense')).toBeNull()
})
