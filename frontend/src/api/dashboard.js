// Analytics API call (frontend Task 89, backend Task 64).
//
// GET /api/dashboard -> the caller's own statistics:
//   { totalAnalyses, totalPrompts, countsByClass, countsBySubtype,
//     attackFrequency: [{ day: 'YYYY-MM-DD', directJailbreak, indirectInjection, safe }],
//     recentActivity, avgResponseTimeMs, simulationsStarted, simulationsCompleted }
//
// attackFrequency covers the last 7 days (the backend default), quiet days
// included as zeros, bucketed by the local calendar day.
// avgResponseTimeMs is the measured model time over warm calls, or null when
// nothing has been measured yet (the one-off model load is excluded).

import { api } from './client.js'

export async function fetchDashboard() {
  const { data } = await api.get('/api/dashboard')
  return data
}
