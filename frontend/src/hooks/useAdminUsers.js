import { useEffect, useState } from 'react'
import { fetchAdminUsersPage } from '../api/admin.js'

// User records for the Admin panel (Task 90 UI, Task 91 wiring), from
// GET /api/admin/users. The table searches in the browser, so every page is
// loaded (100 per request), up to MAX_PAGES as a safety stop.
//   status: 'loading' | 'success' | 'forbidden' (403) | 'error'
const MAX_PAGES = 20

// One User record -> display fields. The role string is kept exactly as sent;
// records without an id are dropped rather than guessed.
function toUser(raw) {
  if (raw?.user_id == null) return null
  const joined = raw.created_at ? new Date(raw.created_at) : null

  return {
    id: raw.user_id,
    name: typeof raw.user_name === 'string' ? raw.user_name : null,
    email: typeof raw.email === 'string' ? raw.email : null,
    role: typeof raw.role === 'string' && raw.role !== '' ? raw.role : null,
    active: raw.is_active !== false,
    joined: joined && !Number.isNaN(joined.getTime()) ? joined : null,
  }
}

async function fetchAllUsers() {
  const users = []
  let total = 0
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const data = await fetchAdminUsersPage(users.length)
    users.push(...(data.users ?? []))
    total = data.total ?? users.length
    if (!data.hasMore || (data.users ?? []).length === 0) break
  }
  return { users, total }
}

export function useAdminUsers() {
  const [state, setState] = useState({ status: 'loading', users: [], total: 0, sample: false })

  useEffect(() => {
    let active = true
    fetchAllUsers()
      .then(({ users, total }) => {
        if (active) setState({ status: 'success', users: users.map(toUser).filter(Boolean), total, sample: false })
      })
      .catch((error) => {
        if (!active) return
        const forbidden = error?.response?.status === 403
        setState({ status: forbidden ? 'forbidden' : 'error', users: [], total: 0, sample: false })
      })
    return () => {
      active = false
    }
  }, [])

  return state
}
