import PageHeader from '../components/PageHeader.jsx'
import AccessDenied from '../components/admin/AccessDenied.jsx'
import AdminPreviewNotice from '../components/admin/AdminPreviewNotice.jsx'
import SystemAnalytics from '../components/admin/SystemAnalytics.jsx'
import SystemHealthPanel from '../components/admin/SystemHealthPanel.jsx'
import UserManagementTable from '../components/admin/UserManagementTable.jsx'
import { useAdminUsers } from '../hooks/useAdminUsers.js'

const DATA_STATE = {
  loading: 'Loading',
  forbidden: 'Access denied',
  error: 'Could not load',
}

// Admin panel (Task 90 UI, Task 91 wiring). The users table comes from
// GET /api/admin/users. Access is enforced by the backend: a non-admin gets
// 403 and sees AccessDenied. The sidebar shows the link to admins only.
function AdminPage() {
  const { status, users, total, sample } = useAdminUsers()

  let dataState = DATA_STATE[status]
  if (status === 'success') dataState = sample ? 'Sample data' : 'Live'

  return (
    <div className="flex flex-col gap-6 lg:gap-8">
      <PageHeader
        eyebrow="Administration"
        title="Admin Panel"
        description="Registered user accounts, their roles and the status of PromptShield’s services."
      >
        <p className="font-mono text-[11px] tracking-widest text-fg-muted uppercase sm:text-right">
          Admin data · <span className={sample || status === 'forbidden' ? 'text-warning' : 'text-accent'}>{dataState}</span>
        </p>
      </PageHeader>

      <AdminPreviewNotice sample={sample} />

      {status === 'forbidden' ? (
        <AccessDenied />
      ) : (
        <>
          {/* TC-12: system-wide statistics, once the backend has confirmed admin access. */}
          {status === 'success' && <SystemAnalytics />}
          <UserManagementTable status={status} users={users} total={total} sample={sample} />
          <SystemHealthPanel backendStatus={status} />
        </>
      )}
    </div>
  )
}

export default AdminPage
