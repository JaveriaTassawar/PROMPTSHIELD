
import { api } from './client.js'

// Fetch statistics for the authenticated user.
export async function fetchDashboard() {
  const { data } = await api.get('/api/dashboard')
  return data
}
