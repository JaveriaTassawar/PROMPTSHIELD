// Testing Task 94 -- SDS Test Design TC-03 and TC-04 (login), at the UI
// level: the real LoginPage, DashboardPage and route guard, with only the
// sign-in call replaced. The API side is in backend/tests/test_acceptance.py.
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { RequireAuth } from '../auth/RequireAuth.jsx'
import DashboardPage from '../pages/DashboardPage.jsx'
import LoginPage from '../pages/LoginPage.jsx'
import { renderWithAuth } from './renderWithAuth.jsx'

async function signIn(user, password = 'a-strong-password') {
  await user.type(screen.getByLabelText('Email Address'), 'jawaria@ucp.edu.pk')
  await user.type(screen.getByLabelText('Password'), password)
  await user.click(screen.getByRole('button', { name: 'Sign In' }))
}

describe('Login', () => {
  it('TC-03: valid credentials redirect to the dashboard', async () => {
    const login = vi.fn().mockResolvedValue({ user_name: 'Jawaria' })
    const user = userEvent.setup()

    renderWithAuth({ '/login': <LoginPage />, '/dashboard': <DashboardPage /> }, { path: '/login', auth: { login } })
    await signIn(user)

    expect(login).toHaveBeenCalledWith({ email: 'jawaria@ucp.edu.pk', password: 'a-strong-password' })
    expect(await screen.findByRole('heading', { name: 'Security Overview' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Sign In' })).not.toBeInTheDocument()
  })

  it('TC-03: a signed-out user opening a protected page is sent to sign in', async () => {
    renderWithAuth({ '/login': <LoginPage />, '/analytics': <RequireAuth /> }, { path: '/analytics' })

    expect(await screen.findByRole('button', { name: 'Sign In' })).toBeInTheDocument()
  })

  it('TC-03: after signing in, they return to the page they asked for', async () => {
    const login = vi.fn().mockResolvedValue({ user_name: 'Jawaria' })
    const user = userEvent.setup()

    // The state RequireAuth leaves when it redirects from /analytics.
    renderWithAuth(
      { '/login': <LoginPage />, '/analytics': <p>Analytics page</p> },
      { path: { pathname: '/login', state: { from: '/analytics' } }, auth: { login } },
    )
    await signIn(user)

    expect(await screen.findByText('Analytics page')).toBeInTheDocument()
  })

  it('TC-04: invalid credentials show an authentication error', async () => {
    // What the backend returns for a wrong password or unknown email (401).
    const login = vi.fn().mockRejectedValue({ response: { status: 401, data: { detail: 'Incorrect email or password.' } } })
    const user = userEvent.setup()

    renderWithAuth({ '/login': <LoginPage />, '/dashboard': <DashboardPage /> }, { path: '/login', auth: { login } })
    await signIn(user, 'wrong-password')

    expect(await screen.findByText('Incorrect email or password.')).toBeInTheDocument()
    // Still on the sign-in form, not the dashboard.
    expect(screen.getByRole('button', { name: 'Sign In' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Security Overview' })).not.toBeInTheDocument()
  })

  it('TC-04: a deactivated account is told so', async () => {
    const login = vi.fn().mockRejectedValue({
      response: { status: 403, data: { detail: 'This account has been deactivated.' } },
    })
    const user = userEvent.setup()

    renderWithAuth({ '/login': <LoginPage /> }, { path: '/login', auth: { login } })
    await signIn(user)

    expect(await screen.findByText('This account has been deactivated.')).toBeInTheDocument()
  })
})
