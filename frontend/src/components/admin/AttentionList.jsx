import { Link } from 'react-router-dom'
import { AlertTriangleIcon, ShieldCheckIcon } from '../icons.jsx'

const plural = (count, one, many) => `${count} ${count === 1 ? one : many}`

// What an admin should act on, worked out only from live figures.
function findIssues({ overview, healthStatus, health }) {
  const issues = []
  if (healthStatus === 'unreachable') issues.push({ urgent: true, text: 'The backend isn’t answering. Check that it’s running.' })
  if (health && !health.database_available) issues.push({ urgent: true, text: 'The database can’t be read. Check the backend log.' })
  if (health && !health.model_available) {
    issues.push({ urgent: true, text: 'The detection model is offline, so new prompts aren’t being analysed. Set it up with section 6 of SETUP.md.' })
  }
  const { critical, notAnalysed } = overview.last24h
  if (critical > 0) issues.push({ urgent: true, text: `${plural(critical, 'critical attack', 'critical attacks')} in the last 24 hours.` })
  if (notAnalysed > 0) issues.push({ text: `${plural(notAnalysed, 'prompt was', 'prompts were')} submitted but not analysed in the last 24 hours.` })
  if (overview.users.activeAdmins === 1) {
    issues.push({ text: 'There’s only one active admin. Add a second so nobody gets locked out.', to: '/admin?tab=users', link: 'Open users' })
  }
  return issues
}

function AttentionList(props) {
  const issues = findIssues(props)
  if (issues.length === 0) {
    return (
      <p className="flex items-center gap-2.5 text-sm text-fg-muted">
        <ShieldCheckIcon className="h-5 w-5 text-safe" />
        Nothing needs your attention.
      </p>
    )
  }
  return (
    <section aria-label="Needs attention" className="rounded-card border border-warning/30 bg-warning/5 px-5 py-1">
      <ul className="divide-y divide-border/60">
        {issues.map((issue) => (
          <li key={issue.text} className="flex items-start gap-3 py-3 text-sm text-fg">
            <AlertTriangleIcon className={`h-5 w-5 shrink-0 ${issue.urgent ? 'text-danger' : 'text-warning'}`} />
            <span className="flex-1">{issue.text}</span>
            {issue.to && (
              <Link to={issue.to} className="shrink-0 font-medium text-accent underline-offset-4 hover:underline">
                {issue.link}
              </Link>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

export default AttentionList
