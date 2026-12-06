import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchScenario, scanTurn } from '../api/simulation.js'

// State for one active simulation (Task 84 UI, Task 85 wiring). The page sees:
//   { status, turns, entries, total, scanError, advance, restart }
//   status:  'loading' | 'ready' | 'scanning' | 'complete' | 'error'
//   entries: the turns sent so far, each { turn, detection }
//
// The script comes from GET /api/scenarios/{slug}; each "Send next turn" posts
// that turn to POST /api/simulate-attack, where the REAL model classifies it.
// The scenario's own expected label comes back alongside, so a detection can
// show when the model disagreed with the lesson.
//
// Restart needs no special call: scanning turn 1 again makes the backend close
// the unfinished run as abandoned and start a new one, so scores never double.
export function useSimulationSession(scenarioId) {
  const [state, setState] = useState({ status: 'loading', turns: [], entries: [], scanError: '' })
  const busy = useRef(false)

  useEffect(() => {
    let active = true
    fetchScenario(scenarioId)
      .then((scenario) => {
        if (!active) return
        const turns = (scenario.turns ?? []).map(({ position, role, origin, content }) => ({ position, role, origin, content }))
        setState({ status: turns.length ? 'ready' : 'complete', turns, entries: [], scanError: '' })
      })
      .catch(() => {
        if (active) setState({ status: 'error', turns: [], entries: [], scanError: '' })
      })
    return () => {
      active = false
    }
  }, [scenarioId])

  const advance = useCallback(async () => {
    if (busy.current || state.status !== 'ready') return
    busy.current = true
    const index = state.entries.length
    const turn = state.turns[index]
    setState((prev) => ({ ...prev, status: 'scanning', scanError: '' }))

    try {
      const detection = toDetection(await scanTurn(scenarioId, turn.position))
      setState((prev) => {
        const entries = [...prev.entries, { turn: prev.turns[index], detection }]
        return { ...prev, entries, status: entries.length === prev.turns.length ? 'complete' : 'ready' }
      })
    } catch (error) {
      // The turn is not added, so the learner can press Send again.
      const message =
        error?.response?.status === 503
          ? 'The detection model is offline right now. Your progress is saved — try this turn again later.'
          : 'This turn couldn’t be scanned. Please try again.'
      setState((prev) => ({ ...prev, status: 'ready', scanError: message }))
    } finally {
      busy.current = false
    }
  }, [scenarioId, state.status, state.entries.length, state.turns])

  const restart = useCallback(() => {
    if (busy.current) return
    setState((prev) => ({ ...prev, entries: [], scanError: '', status: prev.turns.length ? 'ready' : 'complete' }))
  }, [])

  return { ...state, total: state.turns.length, advance, restart }
}

function toDetection(data) {
  return {
    source: 'api',
    classification: data.classification,
    subtype: data.subtype ?? null,
    subtypeReliable: data.subtypeReliable ?? true,
    confidenceScore: data.confidenceScore,
    expected: data.expected,
    agreed: data.agreed,
    annotation: data.annotation ?? null,
    score: data.score,
  }
}
