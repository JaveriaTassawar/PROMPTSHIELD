import Alert from '../components/Alert.jsx'
import DownloadReportButton from '../components/DownloadReportButton.jsx'
import PageHeader from '../components/PageHeader.jsx'
import AttackFrequencyChart from '../components/analytics/AttackFrequencyChart.jsx'
import MetricTile from '../components/analytics/MetricTile.jsx'
import SampleDataBanner from '../components/analytics/SampleDataBanner.jsx'
import SeverityBreakdown from '../components/analytics/SeverityBreakdown.jsx'
import SubtypeBreakdownTable from '../components/analytics/SubtypeBreakdownTable.jsx'
import { OFFLINE_MODEL_ACCURACY, formatAccuracy } from '../config/modelMetrics.js'
import { findNavItem } from '../config/navigation.js'
import { useDashboardStats } from '../hooks/useDashboardStats.js'

const NAV_ITEM = findNavItem('/analytics')

const DATA_STATE = {
  loading: 'Loading',
  error: 'Could not load',
}

// Analytics (Task 88 UI, Task 89 wiring). Figures come from GET /api/dashboard
// and describe the signed-in user's own analyses. The model accuracy tile is
// the fixed offline test score, labelled as such.
function AnalyticsPage() {
  const { status, stats } = useDashboardStats()
  const loading = status === 'loading'
  const sample = stats?.sample === true

  let dataState = DATA_STATE[status]
  if (status === 'success') dataState = sample ? 'Sample data' : 'Connected'

  let totalNote = 'Loading dashboard statistics'
  if (status === 'error') totalNote = 'Could not be loaded'
  else if (sample) totalNote = 'Sample value · not real'
  else if (status === 'success') totalNote = 'Prompts analysed'

  let responseNote = 'Loading response times'
  if (status === 'error') responseNote = 'Could not be loaded'
  else if (sample && stats.avgResponseTimeMs != null) responseNote = 'Sample value · not measured'
  else if (status === 'success') {
    responseNote = stats.avgResponseTimeMs != null ? 'Measured model time · your analyses' : 'Nothing measured yet'
  }

  return (
    <div className="flex flex-col gap-6 lg:gap-8">
      <PageHeader
        eyebrow={NAV_ITEM.eyebrow}
        title={NAV_ITEM.label}
        description="Attack frequency, headline figures and a breakdown of detected attack sub-types."
      >
        <div className="flex flex-col gap-2 sm:items-end">
          <p className="font-mono text-[11px] tracking-widest text-fg-muted uppercase sm:text-right">
            Analytics data · <span className={sample ? 'text-warning' : 'text-accent'}>{dataState}</span>
          </p>
          {/* Task 109: every analysis on the account (GET /api/report). */}
          {status === 'success' && stats.totalAnalyses > 0 && <DownloadReportButton label="Download all analyses (CSV)" />}
        </div>
      </PageHeader>

      {sample && <SampleDataBanner />}

      {status === 'error' && (
        <Alert variant="error">Analytics could not be loaded. Refresh the page to try again.</Alert>
      )}

      <section aria-label="Headline figures" className="grid gap-4 sm:grid-cols-3">
        <MetricTile
          label="Total analyses"
          value={stats?.totalAnalyses?.toLocaleString()}
          note={totalNote}
          loading={loading}
          sample={sample}
        />
        <MetricTile
          label="Offline model accuracy"
          value={formatAccuracy(OFFLINE_MODEL_ACCURACY.value)}
          note={OFFLINE_MODEL_ACCURACY.source}
          valueClassName="text-safe"
        />
        <MetricTile
          label="Avg response time"
          value={formatDuration(stats?.avgResponseTimeMs)}
          note={responseNote}
          loading={loading}
          sample={sample}
        />
      </section>

      <AttackFrequencyChart frequency={stats?.frequency ?? null} loading={loading} sample={sample} />

      <SeverityBreakdown counts={stats?.severity ?? null} title="Your analyses by severity" loading={loading} />

      <SubtypeBreakdownTable
        subtypes={stats?.subtypes ?? null}
        totalAttacks={stats?.totalAttacks ?? 0}
        attacksWithoutSubtype={stats?.attacksWithoutSubtype ?? 0}
        loading={loading}
        sample={sample}
      />
    </div>
  )
}

// Model time is usually tens of milliseconds, which "0.01s" would hide.
function formatDuration(ms) {
  if (ms == null) return null
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(2)} s`
}

export default AnalyticsPage
