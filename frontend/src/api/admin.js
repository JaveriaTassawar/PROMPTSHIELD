// Admin API calls (frontend Task 91, backend Task 65, and account management).
//
// Every endpoint here answers 401 without a session (the axios interceptor
// signs the user out) and 403 for any non-admin account. The backend re-reads
// the role on every request, so a demoted admin is refused on their next call.
// A change answers 409 when it targets your own account or the last active
// admin; its `detail` says which.

import { api } from './client.js'

// GET /api/admin/overview?range=24h|7d|30d -> what is happening right now:
//   { generatedAt, users, last24h, series: [{ hour, safe, directJailbreak,
//     indirectInjection }], events: [{ key, kind, at, actor, ... }] }
// Read from the database on every call. No prompt text.
export async function fetchAdminOverview({ range }) {
  const { data } = await api.get('/api/admin/overview', { params: { range } })
  return data
}

// GET /api/admin/users -> one page of accounts, newest first:
//   { users: [{ user_id, user_name, email, role, is_active, created_at,
//       lastSeenAt, promptsSubmitted, attacksDetected }],
//     total, limit, offset, hasMore }
// `role`, `status` ('active' | 'inactive'), `search` and
// `sort` ('newest' | 'last_active') are optional.
export async function fetchAdminUsersPage({ limit, offset, search, role, status, sort }) {
  const { data } = await api.get('/api/admin/users', {
    params: { limit, offset, search: search || undefined, role: role || undefined, status: status || undefined, sort },
  })
  return data
}

// GET /api/admin/users/{id} -> the same fields plus simulationsStarted,
// modulesCompleted, lastPromptAt, recentAnalyses and isLastActiveAdmin. Counts only, never prompt text.
export async function fetchAdminUser(userId) {
  const { data } = await api.get(`/api/admin/users/${userId}`)
  return data
}

export async function updateUserRole(userId, role) {
  const { data } = await api.patch(`/api/admin/users/${userId}/role`, { role })
  return data
}

export async function updateUserStatus(userId, isActive) {
  const { data } = await api.patch(`/api/admin/users/${userId}/status`, { is_active: isActive })
  return data
}

export async function deleteUser(userId, confirmEmail) {
  const { data } = await api.delete(`/api/admin/users/${userId}`, { data: { confirm_email: confirmEmail } })
  return data
}

// -> { token, expires_at, expires_in_minutes }. The token is shown once; the
// server keeps only a hash of it.
export async function issuePasswordReset(userId) {
  const { data } = await api.post(`/api/admin/users/${userId}/password-reset`)
  return data
}

// GET /api/admin/audit-log -> { entries: [{ audit_id, created_at, actor_email,
//   action, target_email, detail }], total, limit, offset, hasMore }
export async function fetchAuditLog({ limit, offset, action }) {
  const { data } = await api.get('/api/admin/audit-log', { params: { limit, offset, action: action || undefined } })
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
