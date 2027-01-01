import { useEffect, useState } from 'react'
import { findClassForSubtype } from '../config/detection.js'
import { TRAINING_DIFFICULTY } from '../config/simulation.js'
import { PROGRESS_STATUS } from '../config/progress.js'
import { fetchScenarios } from '../api/simulation.js'

// Scenario catalog for the Simulation Lab, from GET /api/scenarios (Task 85;
// backend Tasks 62-63). Components receive normalised scenarios, so they do
// not depend on the API's field names.
//   status: 'loading' | 'success' | 'error'

// Normalises one catalog entry, linking it to the shared taxonomy. Entries with
// a sub-type or difficulty the app doesn't know are dropped rather than guessed.
function toScenario(raw) {
  const detection = findClassForSubtype(raw.subtype)
  const difficulty = TRAINING_DIFFICULTY[raw.difficulty]
  if (!detection || !difficulty) return null

  return {
    // The backend's slug is the scenario id used in URLs (/simulation/:id).
    id: raw.slug,
    code: raw.code,
    title: raw.title,
    summary: raw.summary,
    objective: raw.objective,
    subtype: raw.subtype,
    subtypeDefinition: detection.subtypeDefinitions?.[raw.subtype],
    detection,
    difficulty,
    // This user's own progress, decided by the backend.
    status: PROGRESS_STATUS[raw.status],
  }
}

export function useSimulationScenarios() {
  const [state, setState] = useState({ status: 'loading', scenarios: [] })

  useEffect(() => {
    let active = true
    fetchScenarios()
      .then((catalog) => {
        if (active) setState({ status: 'success', scenarios: catalog.map(toScenario).filter(Boolean) })
      })
      .catch(() => {
        if (active) setState({ status: 'error', scenarios: [] })
      })
    return () => {
      active = false
    }
  }, [])

  return state
}
