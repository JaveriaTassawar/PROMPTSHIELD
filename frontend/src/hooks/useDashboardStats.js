
import { useEffect, useState } from 'react'
import { DETECTION_CLASSES } from '../config/detection.js'
import { fetchDashboard } from '../api/dashboard.js'

// All supported attack subtypes in taxonomy order.
export const ALL_SUBTYPES = DETECTION_CLASSES.flatMap(
  (detection) =>
    detection.subtypes.map((name) => ({
      name,
      detection,
    }))
)

function toPercent(count, total) {
  return total > 0
    ? Math.round((count / total) * 1000) / 10
    : 0
}

function toCount(value) {
  return Number.isInteger(value) && value >= 0
    ? value
    : null
}

function toStats(raw) {
  const counted = ALL_SUBTYPES.map((subtype) => ({
    ...subtype,
    count: toCount(raw.countsBySubtype?.[subtype.name]) ?? 0,
  }))

  const totalAttacks = counted.reduce(
    (sum, subtype) => sum + subtype.count,
    0
  )

  // Backend uses "day"; chart expects "point".
  const frequency = Array.isArray(raw.attackFrequency)
    ? raw.attackFrequency.map((item) => ({
        point: item.day,
        directJailbreak: item.directJailbreak ?? 0,
        indirectInjection: item.indirectInjection ?? 0,
      }))
    : null

  return {
    sample: false,
    totalAnalyses: toCount(raw.totalAnalyses),
    totalAttacks,
    subtypes: counted
      .map((subtype) => ({
        ...subtype,
        percent: toPercent(subtype.count, totalAttacks),
      }))
      .sort((a, b) => b.count - a.count),
    frequency,
    avgResponseTimeMs:
      typeof raw.avgResponseTimeMs === 'number'
        ? raw.avgResponseTimeMs
        : null,
  }
}

export function useDashboardStats() {
  const [state, setState] = useState({
    status: 'loading',
    stats: null,
  })

  useEffect(() => {
    let active = true

    fetchDashboard()
      .then((raw) => {
        if (!active) return

        setState({
          status: 'success',
          stats: toStats(raw),
        })
      })
      .catch(() => {
        if (!active) return

        setState({
          status: 'error',
          stats: null,
        })
      })

    return () => {
      active = false
    }
  }, [])

  return state
}
