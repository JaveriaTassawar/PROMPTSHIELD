import { useMemo } from 'react'
import { fetchAdminUsersPage } from '../api/admin.js'
import { parseApiDate } from '../utils/dates.js'
import { useAdminQuery } from './useAdminQuery.js'

export const USERS_PER_PAGE = 10

// One User record -> display fields. The role string is kept exactly as sent;
// records without an id are dropped rather than guessed.
function toUser(raw) {
  if (raw?.user_id == null) return null
  return {
    id: raw.user_id,
    name: typeof raw.user_name === 'string' ? raw.user_name : null,
    email: typeof raw.email === 'string' ? raw.email : null,
    role: typeof raw.role === 'string' && raw.role !== '' ? raw.role : null,
    active: raw.is_active !== false,
    joined: parseApiDate(raw.created_at),
    lastSeen: parseApiDate(raw.lastSeenAt),
    prompts: raw.promptsSubmitted ?? 0,
    attacks: raw.attacksDetected ?? 0,
  }
}

// Matches ACTIVE_NOW in backend/app/services/admin_overview.py.
const ACTIVE_NOW_MS = 5 * 60 * 1000
export const isActiveNow = (lastSeen, now = new Date()) => lastSeen != null && now - lastSeen < ACTIVE_NOW_MS

// One page of accounts for the Admin panel. Search, filters and paging all run
// on the server, so they cover every account and not only the ones on screen.
export function useAdminUsers({ page, search, role, status, sort }, version) {
  const query = useAdminQuery(
    fetchAdminUsersPage,
    { limit: USERS_PER_PAGE, offset: page * USERS_PER_PAGE, search, role, status, sort },
    version,
  )
  const users = useMemo(() => (query.data?.users ?? []).map(toUser).filter(Boolean), [query.data])
  return { ...query, users, total: query.data?.total ?? 0 }
}
