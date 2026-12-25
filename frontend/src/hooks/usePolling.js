import { useEffect } from 'react'

// Calls `tick` every `ms` while the tab is visible, and at once when the
// admin comes back to it. A hidden tab asks the server for nothing.
export function usePolling(tick, ms) {
  useEffect(() => {
    if (!ms) return undefined
    const run = () => {
      if (!document.hidden) tick()
    }
    const timer = setInterval(run, ms)
    document.addEventListener('visibilitychange', run)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', run)
    }
  }, [tick, ms])
}
