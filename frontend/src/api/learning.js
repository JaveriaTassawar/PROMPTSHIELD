// Learning Hub API calls (frontend Task 108; backend Tasks 104 and 105).
//
//   GET /api/tutorials                     -> { tutorials: [...], total, xpPerModule }   (no sign-in)
//   GET /api/learning-progress             -> { modules: [{ module, status, startedAt, completedAt }],
//                                               completed, total, xp }
//   PUT /api/learning-progress/{module}    { status } -> that module's progress
//
// status is 'not_started' | 'in_progress' | 'completed'. Progress belongs to
// the signed-in account, so it follows the user to any browser.

import { api } from './client.js'

export async function fetchTutorials() {
  const { data } = await api.get('/api/tutorials')
  return data
}

export async function fetchLearningProgress() {
  const { data } = await api.get('/api/learning-progress')
  return data
}

export async function saveModuleProgress(moduleId, status) {
  const { data } = await api.put(`/api/learning-progress/${encodeURIComponent(moduleId)}`, { status })
  return data
}
