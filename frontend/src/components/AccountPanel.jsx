import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth.js'
import { UserIcon } from './icons.jsx'

// Signed-in account and Sign out (Task 107), at the foot of the sidebar and
// the mobile drawer. Sign out revokes the token on the server before
// clearing it locally -- see auth/AuthContext.jsx, decision 5.
function AccountPanel({ onSignedOut }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [signingOut, setSigningOut] = useState(false)

  async function handleSignOut() {
    setSigningOut(true)
    await logout()
    onSignedOut?.()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex min-w-0 items-center gap-2.5">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-border bg-surface-raised text-fg-subtle">
          <UserIcon className="h-4 w-4" />
        </span>
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-fg">{user?.user_name ?? 'Signed in'}</p>
          {user?.role && <p className="truncate font-mono text-[11px] text-fg-subtle">{user.role}</p>}
        </div>
      </div>
      <button
        type="button"
        onClick={handleSignOut}
        disabled={signingOut}
        className="w-full rounded-control border border-border bg-canvas/50 px-3 py-2 text-sm font-medium text-fg-muted transition duration-150 ease-snappy hover:border-accent/50 hover:text-fg disabled:opacity-60"
      >
        {signingOut ? 'Signing out…' : 'Sign out'}
      </button>
    </div>
  )
}

export default AccountPanel
