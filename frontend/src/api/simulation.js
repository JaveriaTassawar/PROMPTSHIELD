// Simulation Lab API calls (frontend Task 85, backend Tasks 62-63).
//
//   GET  /api/scenarios          -> [{ slug, code, title, subtype, difficulty, summary, objective }]
//   GET  /api/scenarios/{slug}   -> { ...summary, turns: [{ position, role, origin, content }] }
//   POST /api/simulate-attack    -> one turn classified by the REAL model:
//        { simulationId, turnPosition, classification, subtype, subtypeReliable,
//          confidenceScore, expected, agreed, annotation, isLastTurn, score, ... }
//
// The script deliberately omits each turn's expected label; it arrives one
// turn at a time from simulate-attack, so the lesson is not given away in
// advance. A 503 means the model is not loaded -- progress is still saved.

import { api } from './client.js'

export async function fetchScenarios() {
  const { data } = await api.get('/api/scenarios')
  return data
}

export async function fetchScenario(slug) {
  const { data } = await api.get(`/api/scenarios/${encodeURIComponent(slug)}`)
  return data
}

export async function scanTurn(slug, turnPosition) {
  const { data } = await api.post('/api/simulate-attack', { scenarioSlug: slug, turnPosition })
  return data
}
