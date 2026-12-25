import { useEffect, useState } from 'react'
import { fetchAuditLog } from '../../api/admin.js'
import { AUDIT_ACTIONS } from '../../config/auditActions.js'
import { useAdminQuery } from '../../hooks/useAdminQuery.js'
import { formatDateTime, parseApiDate } from '../../utils/dates.js'
import Alert from '../Alert.jsx'
import Card from '../Card.jsx'
import SelectField from '../SelectField.jsx'
import LiveIndicator from './LiveIndicator.jsx'
import Pagination from './Pagination.jsx'

const ENTRIES_PER_PAGE = 10

const ACTION_OPTIONS = [
  { value: '', label: 'All actions' },
  ...Object.entries(AUDIT_ACTIONS).map(([value, label]) => ({ value, label })),
]

// Who did what to which account, newest first. Read-only by design.
function AuditLogPanel({ version, onForbidden }) {
  const [query, setQuery] = useState({ page: 0, action: '' })
  const { status, data, message, refreshing, updatedAt, stale } = useAdminQuery(
    fetchAuditLog,
    { limit: ENTRIES_PER_PAGE, offset: query.page * ENTRIES_PER_PAGE, action: query.action },
    version,
  )
  const entries = data?.entries ?? []

  useEffect(() => {
    if (status === 'forbidden') onForbidden()
  }, [status, onForbidden])

  return (
    <Card className="p-5">
      <section aria-labelledby="audit-heading" className="flex flex-col gap-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 id="audit-heading" className="font-semibold text-fg">
              Audit log
            </h2>
            <p className="mt-0.5 text-sm text-fg-muted">Every admin change to an account. Entries can’t be edited or removed here.</p>
            <div className="mt-2">
              <LiveIndicator updatedAt={updatedAt} stale={stale} />
            </div>
          </div>
          <SelectField
            id="audit-action"
            label="Action"
            className="sm:w-56"
            options={ACTION_OPTIONS}
            value={query.action}
            onChange={(event) => setQuery({ page: 0, action: event.target.value })}
          />
        </div>

        {status === 'loading' && <p className="text-sm text-fg-muted">Loading audit log…</p>}
        {status === 'error' && <Alert variant="error">The audit log couldn’t be loaded. {message}</Alert>}
        {status === 'success' && entries.length === 0 && (
          <p className="rounded-control border border-dashed border-border px-5 py-8 text-center text-sm text-fg-muted">
            Nothing recorded yet.
          </p>
        )}
        {entries.length > 0 && (
          <div className={`relative -mx-5 overflow-x-auto px-5 transition-opacity ${refreshing ? 'opacity-60' : ''}`} aria-busy={refreshing}>
            <table className="w-full min-w-[44rem] text-left text-sm">
              <caption className="sr-only">Audit log entries</caption>
              <thead>
                <tr className="border-b border-border text-xs text-fg-muted">
                  {['Time', 'Action', 'Account', 'Done by'].map((heading) => (
                    <th key={heading} scope="col" className="py-2 pr-4 font-medium">
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {entries.map((entry) => (
                  <tr key={entry.audit_id} className="border-b border-border/50 last:border-b-0">
                    <td className="py-2.5 pr-4 whitespace-nowrap text-fg-muted">{formatDateTime(parseApiDate(entry.created_at))}</td>
                    <td className="py-2.5 pr-4 text-fg">
                      {AUDIT_ACTIONS[entry.action] ?? entry.action}
                      {entry.detail && <span className="block text-xs text-fg-muted">{entry.detail}</span>}
                    </td>
                    <td className="py-2.5 pr-4 text-fg-muted">{entry.target_email}</td>
                    <td className="py-2.5 pr-4 text-fg-muted">{entry.actor_email}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination
          label="Audit log pages"
          page={query.page}
          pageSize={ENTRIES_PER_PAGE}
          total={data?.total ?? 0}
          disabled={refreshing}
          onChange={(page) => setQuery({ ...query, page })}
        />
      </section>
    </Card>
  )
}

export default AuditLogPanel
