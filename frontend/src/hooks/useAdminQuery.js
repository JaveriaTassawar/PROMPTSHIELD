import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/client.js'
import { usePolling } from './usePolling.js'

export const LIVE_MS = 5000

const INITIAL = { key: null, status: 'loading', data: null, message: '', updatedAt: null, stale: false }

// Loads admin data and keeps it live: again when `params` or `version` changes,
// and quietly every `pollMs`.
//   status: 'loading' | 'success' | 'forbidden' (403) | 'error'
//   refreshing: the shown data is for earlier params, and new data is coming
//   stale: the last quiet reload failed, so the shown data is from `updatedAt`
// An answer that arrives after a newer request was made is dropped.
// `load` must be a stable function, such as one imported from api/admin.js.
export function useAdminQuery(load, params, version = 0, pollMs = LIVE_MS) {
  const key = JSON.stringify([params, version])
  const [state, setState] = useState(INITIAL)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let active = true
    load(JSON.parse(key)[0])
      .then((data) => {
        if (active) setState({ key, status: 'success', data, message: '', updatedAt: new Date(), stale: false })
      })
      .catch((error) => {
        if (!active) return
        if (error?.response?.status === 403) {
          setState({ ...INITIAL, key, status: 'forbidden', message: errorMessage(error) })
          return
        }
        setState((current) =>
          // A missed quiet reload keeps what is on screen and says it is old.
          current.key === key && current.data
            ? { ...current, stale: true }
            : { ...INITIAL, key, status: 'error', message: errorMessage(error) },
        )
      })
    return () => {
      active = false
    }
  }, [load, key, tick])

  usePolling(useCallback(() => setTick((n) => n + 1), []), pollMs)

  const { key: loadedKey, ...rest } = state
  return { ...rest, refreshing: loadedKey !== key }
}
