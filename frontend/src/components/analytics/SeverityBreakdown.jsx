import Badge from '../Badge.jsx'
import Card from '../Card.jsx'

// Analyses per severity level (TC-12's "severity metrics"). Every level is
// listed, zeros included, so an absent level reads 0 rather than vanishing.
const LEVELS = [
  { level: 'Critical', variant: 'danger' },
  { level: 'High', variant: 'danger' },
  { level: 'Medium', variant: 'warning' },
  { level: 'Low', variant: 'safe' },
]

function SeverityBreakdown({ counts, title = 'Severity', loading = false }) {
  const total = counts ? Object.values(counts).reduce((sum, n) => sum + (Number(n) || 0), 0) : 0

  return (
    <Card className="p-5">
      <section aria-labelledby="severity-heading" className="flex flex-col gap-3">
        <h2 id="severity-heading" className="font-semibold text-fg">
          {title}
        </h2>
        {loading || !counts ? (
          <p className="text-sm text-fg-muted">{loading ? 'Loading…' : 'Not available'}</p>
        ) : (
          <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {LEVELS.map(({ level, variant }) => (
              <li key={level} className="flex items-center justify-between gap-2 rounded-control border border-border/60 bg-canvas/50 px-3 py-2">
                <Badge variant={variant}>{level}</Badge>
                <span className="font-mono text-lg font-semibold tabular-nums text-fg" aria-label={`${level}: ${counts[level] ?? 0}`}>
                  {counts[level] ?? 0}
                </span>
              </li>
            ))}
          </ul>
        )}
        {!loading && counts && <p className="text-xs text-fg-subtle">{total} analyses in total.</p>}
      </section>
    </Card>
  )
}

export default SeverityBreakdown
