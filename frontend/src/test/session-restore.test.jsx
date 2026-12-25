// A page refresh with a stored token, under StrictMode as in development.
import { StrictMode } from 'react'
import { render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { AuthProvider } from '../auth/AuthContext.jsx'
import { useAuth } from '../auth/useAuth.js'

vi.mock('../api/auth.js', () => ({
  fetchProfile: vi.fn(async () => ({ user_name: 'Boss', role: 'admin' })),
  login: vi.fn(),
  logout: vi.fn(),
}))

function Who() {
  const { status, user } = useAuth()
  return <p>{status === 'authenticated' ? user.user_name : status}</p>
}

afterEach(() => window.localStorage.clear())

it('restores the session after a refresh', async () => {
  window.localStorage.setItem('promptshield.token', 'stored')
  render(
    <StrictMode>
      <AuthProvider>
        <Who />
      </AuthProvider>
    </StrictMode>,
  )
  expect(await screen.findByText('Boss')).toBeInTheDocument()
})
