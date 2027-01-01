import { useState } from 'react'
import { AUDIT_ACTIONS } from '../../config/auditActions.js'
import { findDetectionClass } from '../../config/detection.js'
import { formatAgo, formatDateTime, parseApiDate } from '../../utils/dates.js'
import { LockIcon, ScanIcon, TargetIcon, UserIcon } from '../icons.jsx'

const TONES = { safe: 'text-safe', danger: 'text-danger', warning: 'text-warning' }

function describe(event) {
  if (event.kind === 'joined') return { icon: UserIcon, title: `${event.actor} joined`, note: `As ${event.detail}` }
  if (event.kind === 'simulation') return { icon: TargetIcon, title: `${event.actor} started a simulation`, note: event.detail }
  if (event.kind === 'audit') {
    return {
      icon: LockIcon,
      title: `${AUDIT_ACTIONS[event.action] ?? event.action}: ${event.target}`,
      note: [event.detail, `by ${event.actor}`].filter(Boolean).join(', '),
    }
  }
  const who = event.actor ?? 'A deleted account'
  if (!event.classification) return { icon: ScanIcon, title: `${who} submitted a prompt`, note: 'Not analysed' }
  return {
    icon: ScanIcon,
    tone: TONES[findDetectionClass(event.classification)?.variant],
    title: event.classification === 'Safe' ? `No injection detected in a prompt from ${who}` : `${event.classification} from ${who}`,
    note: [event.subtype, `${event.severity} severity`].filter(Boolean).join(', '),
  }
}

// The newest events across the whole system. Anything that arrives while the
// page is open slides in and stays marked as new.
function ActivityFeed({ events, now }) {
  const [seenAtOpen] = useState(() => new Set(events.map((event) => event.key)))

  if (events.length === 0) return <p className="text-sm text-fg-muted">No activity yet.</p>
  return (
    <ol className="-mr-2 flex max-h-[21rem] flex-col gap-4 overflow-y-auto pr-2" tabIndex={0} aria-label="Latest events">
      {events.map((event) => {
        const { icon: EventIcon, tone = 'text-fg-muted', title, note } = describe(event)
        const at = parseApiDate(event.at)
        const isNew = !seenAtOpen.has(event.key)
        return (
          <li key={event.key} className={`flex gap-3 ${isNew ? 'animate-alert-in' : ''}`}>
            <EventIcon className={`mt-0.5 h-4.5 w-4.5 shrink-0 ${tone}`} />
            <div className="min-w-0 flex-1">
              <p className="text-sm break-words text-fg">
                {title}
                {isNew && <span className="ml-2 rounded-full bg-primary px-1.5 py-0.5 text-[11px] font-semibold text-white">New</span>}
              </p>
              <p className="text-xs break-words text-fg-muted">{note}</p>
            </div>
            <time dateTime={at.toISOString()} title={formatDateTime(at)} className="shrink-0 text-xs text-fg-muted">
              {formatAgo(at, now)}
            </time>
          </li>
        )
      })}
    </ol>
  )
}

export default ActivityFeed
