import Card from '../Card.jsx'
import ProgressBar from '../ProgressBar.jsx'

// Progress from the modules the user has marked complete, saved to their
// account (Task 108). XP is the backend's rule: a flat award per completed
// module (backend/app/services/tutorials.py). `xp` is null when progress
// could not be loaded, so no number is invented.
function LearningProgressSummary({ completed, total, xp }) {
  const valueText = `${completed} of ${total} modules completed`

  return (
    <Card className="grid gap-5 p-5 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:gap-8">
      <ProgressBar label="Your progress" value={completed} max={total} valueText={valueText} />
      <div className="border-t border-border/70 pt-4 sm:border-t-0 sm:border-l sm:pt-0 sm:pl-8">
        <p className="font-mono text-[11px] tracking-widest text-fg-subtle uppercase">XP</p>
        {xp == null ? (
          <p className="mt-1 text-sm font-medium text-fg-muted">Unavailable</p>
        ) : (
          <>
            <p className="mt-1 text-2xl font-semibold text-fg tabular-nums">{xp.toLocaleString()}</p>
            <p className="text-xs text-fg-subtle">Earned by completing modules</p>
          </>
        )}
      </div>
    </Card>
  )
}

export default LearningProgressSummary
