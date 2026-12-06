import { AlertTriangleIcon } from '../icons.jsx'

// Shown only for synthetic sample users, so they can never be mistaken for
// real accounts. (Access control is enforced by the backend since Task 91.)
function AdminPreviewNotice({ sample = false }) {
  if (!sample) return null
  return (
    <div className="flex flex-col gap-3">
      {sample && (
        <div
          role="note"
          aria-label="Sample data notice"
          className="flex items-start gap-3 rounded-card border-2 border-dashed border-warning/60 bg-warning/10 px-4 py-3 text-warning"
        >
          <AlertTriangleIcon className="mt-0.5 h-5 w-5 shrink-0" />
          <div>
            <p className="font-mono text-sm font-bold tracking-widest uppercase">Sample data · Local preview</p>
            <p className="text-sm font-semibold">Not real user accounts</p>
            <p className="mt-1 text-xs text-warning/80">
              The users below are made-up records used only to check this screen’s layout.
            </p>
          </div>
        </div>
      )}
    </div>
  )
}

export default AdminPreviewNotice
