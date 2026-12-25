import { useCallback, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth/useAuth.js'
import AccessDenied from '../components/admin/AccessDenied.jsx'
import AuditLogPanel from '../components/admin/AuditLogPanel.jsx'
import OverviewPanel from '../components/admin/OverviewPanel.jsx'
import UserDialog from '../components/admin/UserDialog.jsx'
import UserManagementTable from '../components/admin/UserManagementTable.jsx'

// The open tab is in the address, so it survives a refresh and can be linked.
const TABS = [
  { id: 'overview', label: 'Overview', to: '/admin' },
  { id: 'users', label: 'Users', to: '/admin?tab=users' },
  { id: 'audit', label: 'Audit log', to: '/admin?tab=audit' },
]

function greeting(name) {
  const hour = new Date().getHours()
  const part = hour < 5 ? 'evening' : hour < 12 ? 'morning' : hour < 17 ? 'afternoon' : 'evening'
  const first = name?.trim().split(/\s+/)[0]
  return first ? `Good ${part}, ${first}` : `Good ${part}`
}

// Admin panel (Tasks 90 and 91, plus account management and the live overview).
//
// The backend enforces access: it re-reads the role on every request. This
// page only avoids asking when the answer is already known (a signed-in
// non-admin), and shows the same screen if the server refuses later, such as
// when another admin removes this one's role mid-session.
function AdminPage() {
  const { user, refreshUser } = useAuth()
  const [params] = useSearchParams()
  const [refused, setRefused] = useState(false)
  const [managedId, setManagedId] = useState(null)
  const [version, setVersion] = useState(0) // goes up after each change, to reload

  const handleForbidden = useCallback(() => {
    setRefused(true)
    setManagedId(null)
    refreshUser?.() // drops the Admin link from the sidebar
  }, [refreshUser])
  const handleChanged = useCallback(() => setVersion((n) => n + 1), [])

  if (refused || (user != null && user.role !== 'admin')) {
    return (
      <>
        <title>Admin Panel · PromptShield</title>
        <AccessDenied />
      </>
    )
  }

  const tab = TABS.find((item) => item.id === params.get('tab')) ?? TABS[0]

  return (
    <div className="flex flex-col gap-6">
      <title>Admin Panel · PromptShield</title>
      <header className="flex flex-col gap-5">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-fg">{greeting(user?.user_name)}</h1>
          <p className="mt-1.5 text-fg-muted">This is the PROMPTSHIELD admin panel. Only admins can see it.</p>
        </div>
        <nav aria-label="Admin sections" className="flex gap-6 border-b border-border">
          {TABS.map((item) => (
            <Link
              key={item.id}
              to={item.to}
              aria-current={item === tab ? 'page' : undefined}
              className={`-mb-px border-b-2 pb-3 text-sm font-medium transition-colors ${
                item === tab ? 'border-accent text-fg' : 'border-transparent text-fg-muted hover:text-fg'
              }`}
            >
              {item.label}
            </Link>
          ))}
        </nav>
      </header>

      {tab.id === 'overview' && <OverviewPanel version={version} onForbidden={handleForbidden} />}
      {tab.id === 'users' && (
        <UserManagementTable version={version} currentUserId={user?.user_id} onManage={setManagedId} onForbidden={handleForbidden} />
      )}
      {tab.id === 'audit' && <AuditLogPanel version={version} onForbidden={handleForbidden} />}

      {managedId != null && (
        <UserDialog
          key={managedId}
          userId={managedId}
          isSelf={managedId === user?.user_id}
          onClose={() => setManagedId(null)}
          onChanged={handleChanged}
          onForbidden={handleForbidden}
        />
      )}
    </div>
  )
}

export default AdminPage
