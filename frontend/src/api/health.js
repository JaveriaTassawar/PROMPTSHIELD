// GET /health (backend Task 38). Three separate facts:
//   status             'ok' whenever the API itself is running
//   database_available a real table could be read just now
//   model_available    the classifier's files and libraries are in place
//                      (model_configured: a path is set at all)

import { api } from './client.js'

export async function fetchHealth() {
  const { data } = await api.get('/health', { timeout: 10000 })
  return data
}
