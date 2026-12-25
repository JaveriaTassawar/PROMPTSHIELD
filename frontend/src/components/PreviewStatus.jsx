
import { useEffect, useState } from 'react'
import { API_BASE_URL } from '../api/client.js'

const CHECK_INTERVAL = 15000

function PreviewStatus({ compact = false, className = '' }) {
  const [status, setStatus] = useState('checking')

  useEffect(() => {
    const controller = new AbortController()
    let active = true

    async function checkBackend() {
      const requestController = new AbortController()
      const timeout = setTimeout(
        () => requestController.abort(),
        5000
      )

      try {
        const response = await fetch(
          `${API_BASE_URL}/health`,
          {
            method: 'GET',
            signal: requestController.signal,
            cache: 'no-store',
          }
        )

        if (!response.ok) {
          throw new Error('Health check failed')
        }

        const data = await response.json()

        if (active) {
          setStatus(
            data.status === 'ok'
              ? 'connected'
              : 'unavailable'
          )
        }
      } catch {
        if (active) {
          setStatus('unavailable')
        }
      } finally {
        clearTimeout(timeout)
      }
    }

    checkBackend()

    const interval = setInterval(
      checkBackend,
      CHECK_INTERVAL
    )

    return () => {
      active = false
      controller.abort()
      clearInterval(interval)
    }
  }, [])

  const connected = status === 'connected'
  const checking = status === 'checking'

  const label = checking
    ? 'Checking backend...'
    : connected
      ? 'Backend connected'
      : 'Backend unavailable'

  return (
    <p
      role="status"
      className={`inline-flex items-center gap-2 rounded-full border border-border/70 bg-surface/60 font-mono tracking-wide text-fg-muted ${
        compact
          ? 'px-2.5 py-1 text-[10px]'
          : 'px-3 py-1.5 text-[11px]'
      } ${className}`}
    >
      <span
        className={`h-2 w-2 shrink-0 rounded-full ${
          checking
            ? 'animate-pulse bg-warning'
            : connected
              ? 'bg-safe'
              : 'bg-danger'
        }`}
        aria-hidden="true"
      />

      {compact && !checking
        ? connected
          ? 'Connected'
          : 'Offline'
        : label}
    </p>
  )
}

export default PreviewStatus
