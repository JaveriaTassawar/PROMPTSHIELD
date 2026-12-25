import { useCallback, useEffect, useState } from 'react'
import { fetchHealth } from '../api/health.js'
import { usePolling } from './usePolling.js'

const CHECK_EVERY_MS = 10000

// GET /health, kept up to date while the overview is open.
//   status: 'checking' | 'reachable' | 'unreachable'
//   health: the response, or null when the API could not be reached
export function useSystemHealth() {
  const [state, setState] = useState({ status: 'checking', health: null })
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let active = true
    fetchHealth()
      .then((health) => active && setState({ status: 'reachable', health }))
      .catch(() => active && setState({ status: 'unreachable', health: null }))
    return () => {
      active = false
    }
  }, [tick])

  usePolling(useCallback(() => setTick((n) => n + 1), []), CHECK_EVERY_MS)
  return state
}
