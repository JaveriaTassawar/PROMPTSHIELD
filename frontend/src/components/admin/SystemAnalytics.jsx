import { fetchAdminAnalytics } from '../../api/admin.js'
import { DETECTION_CLASSES, displayLabel } from '../../config/detection.js'
import { useAdminQuery } from '../../hooks/useAdminQuery.js'
import SeverityBreakdown from '../analytics/SeverityBreakdown.jsx'
import Card from '../Card.jsx'
import CountBars from './CountBars.jsx'

const NO_PARAMS = {}

function Figure({ label, value, note, loading }) {
  return (
    <div>
      <div>
        <p className="text-sm text-fg-muted">{label}</p>
      </div>
      <p className="mt-1 text-2xl font-bold tracking-tight text-fg tabular-nums">{loading ? '…' : (value ?? 'None yet')}</p>
      {note && <p className="text-xs text-fg-muted">{note}</p>}
    </div>
  )
}

// All-time figures for the whole system (TC-12: "prompt statistics, attack
// counts and severity metrics"), from GET /api/admin/analytics. Counts only.
function SystemAnalytics({ roles = [] }) {
  const { status, data } = useAdminQuery(fetchAdminAnalytics, NO_PARAMS)
  const loading = status === 'loading'

  if (status === 'error' || status === 'forbidden') {
    return (
      <Card className="p-5">
        <p className="text-sm text-danger">System analytics couldn’t be loaded. Refresh the page to try again.</p>
      </Card>
    )
  }

  const classes = DETECTION_CLASSES.map(({ label }) => ({ label: displayLabel(label), count: data?.countsByClass?.[label] ?? 0 }))
  const subtypes = Object.entries(data?.countsBySubtype ?? {})
    .map(([label, count]) => ({ label, count }))
    .filter((row) => row.count > 0)
    .sort((a, b) => b.count - a.count)
    .slice(0, 5)
  const latency = data?.avgResponseTimeMs

  return (
    <section aria-labelledby="system-analytics-heading" className="flex flex-col gap-4">
      <div>
        <h2 id="system-analytics-heading" className="font-semibold text-fg">
          System analytics
        </h2>
        <p className="mt-0.5 text-sm text-fg-muted">Everything since launch, across every user. Counts only, never what anyone typed.</p>
      </div>
      <Card className="flex flex-col gap-6 p-5">
        <div className="grid grid-cols-2 gap-5 lg:grid-cols-4">
          <Figure label="Users" value={data?.totalUsers?.toLocaleString()} note={data ? `${data.activeUsers} not deactivated` : ''} loading={loading} />
          <Figure label="Prompts analysed" value={data?.totalAnalyses?.toLocaleString()} note={data?.totalPrompts != null ? `of ${data.totalPrompts} submitted` : ''} loading={loading} />
          <Figure label="Attacks detected" value={data?.totalAttacks?.toLocaleString()} loading={loading} />
          <Figure label="Avg response time" value={latency != null ? `${Math.round(latency)} ms` : null} note="Measured model time" loading={loading} />
        </div>
        <div className="grid gap-8 border-t border-border/60 pt-6 md:grid-cols-3">
          <CountBars title="Results by class" rows={classes} empty="No prompts analysed yet." />
          <CountBars title="Most common attack types" rows={subtypes} empty="No attack types recorded yet." />
          <CountBars title="Users by role" rows={roles} empty="No users yet." />
        </div>
      </Card>
      <SeverityBreakdown counts={data?.countsBySeverity ?? null} title="Severity metrics" loading={loading} />
    </section>
  )
}

export default SystemAnalytics
