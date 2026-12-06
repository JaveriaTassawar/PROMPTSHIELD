import Button from '../Button.jsx'

// Per-user role control required by Task 90, deliberately disabled (Task 110):
// backend Task 65 is list-only until role changes have an audit trail.
// `describedBy` points at the visible reason next to the table.
function RoleControl({ userName, describedBy }) {
  return (
    <Button
      type="button"
      variant="secondary"
      disabled
      aria-describedby={describedBy}
      className="px-3 py-1.5 text-xs whitespace-nowrap"
    >
      Change role
      <span className="sr-only"> for {userName ?? 'this user'}</span>
    </Button>
  )
}

export default RoleControl
