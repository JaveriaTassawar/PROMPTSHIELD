import { Link } from 'react-router-dom'
import Card from '../Card.jsx'
import { LockIcon } from '../icons.jsx'

// Shown when GET /api/admin/users returns 403 (Task 91): the signed-in
// account is not an admin. The backend decides; the frontend only reports it.
function AccessDenied() {
  return (
    <Card className="flex flex-col items-center gap-4 px-6 py-12 text-center" borderClassName="border-danger/40">
      <span className="flex h-14 w-14 items-center justify-center rounded-full border border-danger/40 bg-danger/10 text-danger">
        <LockIcon className="h-6 w-6" />
      </span>
      <div>
        <h2 className="text-lg font-semibold text-fg">Admin access required</h2>
        <p className="mt-1 max-w-md text-sm text-fg-muted">
          Your account doesn’t have permission to view the admin panel. If you think this is a mistake, contact a
          PromptShield administrator.
        </p>
      </div>
      <Link
        to="/dashboard"
        className="text-sm font-medium text-accent underline-offset-4 transition-colors hover:text-fg hover:underline"
      >
        Back to Security Overview
      </Link>
    </Card>
  )
}

export default AccessDenied
