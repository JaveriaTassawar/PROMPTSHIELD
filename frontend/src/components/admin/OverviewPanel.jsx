import { Suspense, lazy, useEffect, useMemo, useState } from 'react'
import { fetchAdminOverview } from '../../api/admin.js'
import { USER_ROLES } from '../../config/roles.js'
import { useAdminQuery } from '../../hooks/useAdminQuery.js'
import { useSystemHealth } from '../../hooks/useSystemHealth.js'
import { buildActivitySeries } from '../../utils/activitySeries.js'
import Alert from '../Alert.jsx'
import Card from '../Card.jsx'
import ActivityFeed from './ActivityFeed.jsx'
import AttentionList from './AttentionList.jsx'
import KeyFigures from './KeyFigures.jsx'
import LiveIndicator from './LiveIndicator.jsx'
import SystemAnalytics from './SystemAnalytics.jsx'
import SystemHealthPanel from './SystemHealthPanel.jsx'

// Loaded on demand so recharts isn't in the main bundle.
const ActivityChart = lazy(() => import('./ActivityChart.jsx'))

const RANGES = [
  { value: '24h', label: '24 hours' },
  { value: '7d', label: '7 days' },
  { value: '30d', label: '30 days' },
]
const ChartSpace = () => <div className="h-72" />

function ActivityOverTime({ hours, generatedAt, range, onRange }) {
  const rows = useMemo(() => buildActivitySeries(hours, range, new Date(generatedAt)), [hours, range, generatedAt])
  const quiet = rows.every((row) => row.safe + row.directJailbreak + row.indirectInjection === 0)

  return (
    <Card className="p-5 lg:col-span-3">
      <section aria-labelledby="over-time-heading" className="flex h-full flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="over-time-heading" className="font-semibold text-fg">
            Prompts analysed
          </h2>
          <div role="group" aria-label="Time range" className="flex rounded-control border border-border p-0.5">
            {RANGES.map((option) => (
              <button
                key={option.value}
                type="button"
                aria-pressed={range === option.value}
                onClick={() => onRange(option.value)}
                className={`rounded-[0.375rem] px-3 py-1 text-sm transition-colors ${
                  range === option.value ? 'bg-primary font-medium text-white' : 'text-fg-muted hover:text-fg'
                }`}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>
        {quiet ? (
          <p className="flex min-h-64 flex-1 items-center justify-center rounded-control border border-dashed border-border px-6 text-center text-sm text-fg-muted">
            No prompts were analysed in this period. New ones appear here within seconds.
          </p>
        ) : (
          <Suspense fallback={<ChartSpace />}>
            <ActivityChart rows={rows} />
          </Suspense>
        )}
      </section>
    </Card>
  )
}

// The live overview: what needs attention, the key figures, activity over time
// and as it happens. Every figure comes from GET /api/admin/overview or
// GET /health, asked again every few seconds.
function OverviewPanel({ version, onForbidden }) {
  const [range, setRange] = useState('24h')
  const { status, data, message, updatedAt, stale } = useAdminQuery(fetchAdminOverview, { range }, version)
  const { status: healthStatus, health } = useSystemHealth()

  useEffect(() => {
    if (status === 'forbidden') onForbidden()
  }, [status, onForbidden])

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-4">
        <LiveIndicator updatedAt={updatedAt} stale={stale} />
        {data && <AttentionList overview={data} healthStatus={healthStatus} health={health} />}
      </div>

      {status === 'loading' && <div className="h-96 animate-pulse rounded-card bg-surface-raised/40" role="status"><span className="sr-only">Loading overview</span></div>}
      {status === 'error' && <Alert variant="error">The overview couldn’t be loaded. {message}</Alert>}

      {data && (
        <>
          <KeyFigures users={data.users} last24h={data.last24h} />
          <div className="grid items-stretch gap-6 lg:grid-cols-5">
            <ActivityOverTime hours={data.series} generatedAt={data.generatedAt} range={range} onRange={setRange} />
            <Card className="p-5 lg:col-span-2">
              <section aria-labelledby="feed-heading" className="flex flex-col gap-4">
                <h2 id="feed-heading" className="font-semibold text-fg">
                  Live activity
                </h2>
                <ActivityFeed events={data.events} now={new Date(data.generatedAt)} />
              </section>
            </Card>
          </div>
        </>
      )}

      <Card className="p-5">
        <SystemHealthPanel status={healthStatus} health={health} />
      </Card>

      {data && (
        <SystemAnalytics roles={USER_ROLES.map((role) => ({ label: role.label, count: data.users.byRole[role.value] ?? 0 }))} />
      )}
    </div>
  )
}

export default OverviewPanel
