import { useEffect, useState } from 'react'
import MetricTile from '../analytics/MetricTile.jsx'
import SeverityBreakdown from '../analytics/SeverityBreakdown.jsx'
import Card from '../Card.jsx'
import { fetchAdminAnalytics } from '../../api/admin.js'
import { DETECTION_CLASSES } from '../../config/detection.js'

// System-wide analytics on the Admin panel (TC-12: "Admin views dashboard
// analytics -- prompt statistics, attack counts and severity metrics"). Every
// user's analyses, from GET /api/admin/analytics. Counts only.
function SystemAnalytics() {
  const [state, setState] = useState({ status: 'loading', data: null })

  useEffect(() => {
    let active = true
    fetchAdminAnalytics()
      .then((data) => active && setState({ status: 'success', data }))
      .catch(() => active && setState({ status: 'error', data: null }))
    return () => {
      active = false
    }
  }, [])

  const { status, data } = state
  const loading = status === 'loading'

  if (status === 'error') {
    return (
      <Card className="p-5">
        <p className="text-sm text-danger">System analytics couldn’t be loaded. Refresh the page to try again.</p>
      </Card>
    )
  }

  return (
    <section aria-labelledby="system-analytics-heading" className="flex flex-col gap-4">
      <div>
        <h2 id="system-analytics-heading" className="font-semibold text-fg">
          System analytics
        </h2>
        <p className="mt-0.5 text-sm text-fg-muted">Across every user. Counts only — no prompt text is shown here.</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricTile label="Users" value={data?.totalUsers?.toLocaleString()} note={data ? `${data.activeUsers} active` : ''} loading={loading} />
        <MetricTile label="Prompts analysed" value={data?.totalAnalyses?.toLocaleString()} note={data ? `${data.totalPrompts} submitted` : ''} loading={loading} />
        <MetricTile label="Attacks detected" value={data?.totalAttacks?.toLocaleString()} valueClassName="text-danger" loading={loading} />
        <MetricTile
          label="Avg response time"
          value={data?.avgResponseTimeMs != null ? `${Math.round(data.avgResponseTimeMs)} ms` : null}
          note={data?.avgResponseTimeMs != null ? 'Measured model time' : 'Nothing measured yet'}
          loading={loading}
        />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-5">
          <h3 className="font-semibold text-fg">Attack counts by class</h3>
          <ul className="mt-3 flex flex-col gap-2">
            {DETECTION_CLASSES.map((detection) => (
              <li key={detection.label} className="flex items-center justify-between text-sm">
                <span className="text-fg-muted">{detection.label}</span>
                <span className="font-mono font-semibold tabular-nums text-fg" aria-label={`${detection.label}: ${data?.countsByClass?.[detection.label] ?? 0}`}>
                  {loading ? '…' : (data?.countsByClass?.[detection.label] ?? 0)}
                </span>
              </li>
            ))}
          </ul>
        </Card>
        <SeverityBreakdown counts={data?.countsBySeverity ?? null} title="Severity metrics" loading={loading} />
      </div>
    </section>
  )
}

export default SystemAnalytics
