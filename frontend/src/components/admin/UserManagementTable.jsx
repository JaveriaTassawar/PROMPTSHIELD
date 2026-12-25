import { useEffect, useState } from 'react'
import Alert from '../Alert.jsx'
import Badge from '../Badge.jsx'
import Button from '../Button.jsx'
import Card from '../Card.jsx'
import FormField from '../FormField.jsx'
import SelectField from '../SelectField.jsx'
import { SearchIcon } from '../icons.jsx'
import { USER_ROLES } from '../../config/roles.js'
import { USERS_PER_PAGE, isActiveNow, useAdminUsers } from '../../hooks/useAdminUsers.js'
import { formatAgo, formatDate, formatDateTime } from '../../utils/dates.js'
import LiveIndicator from './LiveIndicator.jsx'
import Pagination from './Pagination.jsx'
import UserAvatar from './UserAvatar.jsx'

const SEARCH_DELAY_MS = 300
const ROLE_OPTIONS = [{ value: '', label: 'All roles' }, ...USER_ROLES]
const STATUS_OPTIONS = [
  { value: '', label: 'Active and inactive' },
  { value: 'active', label: 'Active only' },
  { value: 'inactive', label: 'Inactive only' },
]
const SORT_OPTIONS = [
  { value: 'newest', label: 'Newest first' },
  { value: 'last_active', label: 'Last active' },
]

// Registered accounts (Tasks 90 and 91). `version` changes after an account is
// edited, which reloads the current page. `onForbidden` is called if the
// server says this session is no longer an admin.
function UserManagementTable({ version, currentUserId, onManage, onForbidden }) {
  const [typed, setTyped] = useState('')
  const [query, setQuery] = useState({ page: 0, search: '', role: '', status: '', sort: 'newest' })
  const { status, users, total, message, refreshing, updatedAt, stale } = useAdminUsers(query, version)

  // Search once typing pauses, not on every key.
  useEffect(() => {
    const search = typed.trim()
    const timer = setTimeout(() => {
      setQuery((current) => (current.search === search ? current : { ...current, search, page: 0 }))
    }, SEARCH_DELAY_MS)
    return () => clearTimeout(timer)
  }, [typed])

  useEffect(() => {
    if (status === 'forbidden') onForbidden()
  }, [status, onForbidden])

  // Deleting the only account on the last page leaves that page empty.
  const lastPage = Math.max(0, Math.ceil(total / USERS_PER_PAGE) - 1)
  if (status === 'success' && !refreshing && query.page > lastPage) setQuery({ ...query, page: lastPage })

  const filter = (name) => (event) => setQuery({ ...query, [name]: event.target.value, page: 0 })
  const filtered = Boolean(query.search || query.role || query.status)

  let body
  if (status === 'loading') {
    body = (
      <div className="flex flex-col gap-2" aria-busy="true">
        <span className="sr-only">Loading users</span>
        {[0, 1, 2].map((row) => (
          <div key={row} className="h-10 animate-pulse rounded-control bg-surface-raised/60" />
        ))}
      </div>
    )
  } else if (status !== 'success') {
    body = <Alert variant="error">Users couldn’t be loaded. {message}</Alert>
  } else if (users.length === 0) {
    body = (
      <p className="rounded-control border border-dashed border-border px-5 py-8 text-center text-sm text-fg-muted">
        {filtered ? 'No accounts match these filters.' : 'No user accounts yet.'}
      </p>
    )
  } else {
    body = (
      <div className={`relative -mx-5 overflow-x-auto px-5 transition-opacity ${refreshing ? 'opacity-60' : ''}`} aria-busy={refreshing}>
        <table className="w-full min-w-[56rem] text-left text-sm">
          <caption className="sr-only">User accounts</caption>
          <thead>
            <tr className="border-b border-border text-xs text-fg-muted">
              {['Account', 'Role', 'Status', 'Last active', 'Prompts', 'Attacks', 'Registered'].map((heading) => (
                <th key={heading} scope="col" className="py-2 pr-4 font-medium">
                  {heading}
                </th>
              ))}
              <th scope="col" className="py-2">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <tr key={user.id} className="border-b border-border/50 last:border-b-0">
                <th scope="row" className="py-2.5 pr-4 font-medium text-fg">
                  <div className="flex items-center gap-3">
                    <UserAvatar name={user.name} activeNow={isActiveNow(user.lastSeen, updatedAt)} />
                    <div>
                      {user.name ?? '—'}
                      {user.id === currentUserId && <span className="font-normal text-fg-muted"> (you)</span>}
                      <span className="block font-normal text-fg-muted">{user.email ?? '—'}</span>
                    </div>
                  </div>
                </th>
                <td className="py-2.5 pr-4 text-fg">{user.role ?? '—'}</td>
                <td className="py-2.5 pr-4">
                  <Badge variant={user.active ? 'safe' : 'neutral'}>{user.active ? 'Active' : 'Inactive'}</Badge>
                </td>
                <td className="py-2.5 pr-4 whitespace-nowrap text-fg-muted" title={user.lastSeen ? formatDateTime(user.lastSeen) : undefined}>
                  {isActiveNow(user.lastSeen, updatedAt) ? <span className="text-safe">Active now</span> : formatAgo(user.lastSeen, updatedAt)}
                </td>
                <td className="py-2.5 pr-4 text-fg tabular-nums">{user.prompts}</td>
                <td className={`py-2.5 pr-4 tabular-nums ${user.attacks > 0 ? 'text-danger' : 'text-fg'}`}>{user.attacks}</td>
                <td className="py-2.5 pr-4 whitespace-nowrap text-fg-muted">
                  {user.joined ? <time dateTime={user.joined.toISOString()}>{formatDate(user.joined)}</time> : '—'}
                </td>
                <td className="py-2.5 text-right">
                  <Button type="button" variant="secondary" className="px-3 py-1.5 text-xs" onClick={() => onManage(user.id)}>
                    Manage{' '}
                    {/* The space sits outside the span: some accessibility engines
                        drop a span's leading space and read "ManageSara". */}
                    <span className="sr-only">{user.name ?? user.email}</span>
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    )
  }

  return (
    <Card className="p-5">
      <section aria-labelledby="users-heading" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="users-heading" className="font-semibold text-fg">
            Registered users
          </h2>
          <LiveIndicator updatedAt={updatedAt} stale={stale} />
        </div>
        <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-[1fr_10rem_12rem_10rem]">
          <div className="sm:col-span-3 lg:col-span-1">
          <FormField
            id="user-search"
            type="search"
            label="Search"
            placeholder="Name or email"
            icon={SearchIcon}
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
            autoComplete="off"
          />
          </div>
          <SelectField id="user-role-filter" label="Role" options={ROLE_OPTIONS} value={query.role} onChange={filter('role')} />
          <SelectField id="user-status-filter" label="Status" options={STATUS_OPTIONS} value={query.status} onChange={filter('status')} />
          <SelectField id="user-sort" label="Sort by" options={SORT_OPTIONS} value={query.sort} onChange={filter('sort')} />
        </div>
        {body}
        <Pagination
          label="User pages"
          page={query.page}
          pageSize={USERS_PER_PAGE}
          total={total}
          disabled={refreshing}
          onChange={(page) => setQuery({ ...query, page })}
        />
      </section>
    </Card>
  )
}

export default UserManagementTable
