// Testing Task 93 -- SDS Test Design TC-01 and TC-02 (registration), at the
// UI level: the real RegisterPage and DashboardPage, with only the network
// calls replaced. The API side is covered by backend/tests/test_acceptance.py.
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import DashboardPage from '../pages/DashboardPage.jsx'
import RegisterPage from '../pages/RegisterPage.jsx'
import { renderWithAuth } from './renderWithAuth.jsx'

vi.mock('../api/auth.js', () => ({ register: vi.fn() }))
import { register } from '../api/auth.js'

async function fillAndSubmit(user) {
  await user.type(screen.getByLabelText('Full Name'), 'Jawaria Tassawar')
  await user.type(screen.getByLabelText('Email Address'), 'jawaria@ucp.edu.pk')
  await user.type(screen.getByLabelText('Password'), 'a-strong-password')
  await user.click(screen.getByLabelText('Student'))
  await user.click(screen.getByRole('button', { name: 'Create Account' }))
}

describe('Registration', () => {
  beforeEach(() => vi.clearAllMocks())

  it('TC-01: valid details create the account and a confirmation is displayed', async () => {
    register.mockResolvedValue({ user_id: 1 })
    const login = vi.fn().mockResolvedValue({ user_name: 'Jawaria Tassawar' })
    const user = userEvent.setup()

    renderWithAuth(
      { '/register': <RegisterPage />, '/dashboard': <DashboardPage /> },
      { path: '/register', auth: { login, user: { user_name: 'Jawaria Tassawar' } } },
    )
    await fillAndSubmit(user)

    expect(register).toHaveBeenCalledWith({
      name: 'Jawaria Tassawar',
      email: 'jawaria@ucp.edu.pk',
      password: 'a-strong-password',
      role: 'student',
    })
    expect(login).toHaveBeenCalledWith({ email: 'jawaria@ucp.edu.pk', password: 'a-strong-password' })
    expect(await screen.findByText(/your account has been created successfully/i)).toBeInTheDocument()
  })

  it('TC-02: an existing email shows "Email already exists"', async () => {
    // What the backend returns for a duplicate (409, SDS-worded detail).
    register.mockRejectedValue({ response: { status: 409, data: { detail: 'Email already exists.' } } })
    const login = vi.fn()
    const user = userEvent.setup()

    renderWithAuth({ '/register': <RegisterPage /> }, { path: '/register', auth: { login } })
    await fillAndSubmit(user)

    expect(await screen.findByText('Email already exists.')).toBeInTheDocument()
    // Still on the form, not signed in.
    expect(login).not.toHaveBeenCalled()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Create Account' })).toBeEnabled())
  })
})
