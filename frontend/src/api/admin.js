// Admin API call (frontend Task 91, backend Task 65).
//
// GET /api/admin/users?limit=&offset= -> one page of accounts, newest first:
//   { users: [{ user_id, user_name, email, role, is_active, created_at }],
//     total, limit, offset, hasMore }
//
// 401 without a session (the axios interceptor signs the user out), 403 for
// any non-admin account. The backend re-reads the role on every request, so
// a demoted admin is refused on their next call.

import { api } from './client.js'

export const ADMIN_PAGE_SIZE = 100 // the backend's maximum

export async function fetchAdminUsersPage(offset = 0) {
  const { data } = await api.get('/api/admin/users', { params: { limit: ADMIN_PAGE_SIZE, offset } })
  return data
}

// GET /api/admin/analytics -> system-wide statistics (TC-12): every user's
// analyses counted the same way as the per-user dashboard. Counts only, no
// prompt text.
//   { totalUsers, activeUsers, totalPrompts, totalAnalyses, totalAttacks,
//     countsByClass, countsBySubtype, countsBySeverity, avgResponseTimeMs }
export async function fetchAdminAnalytics() {
  const { data } = await api.get('/api/admin/analytics')
  return data
}
