import { useEffect, useState } from 'react'
import { DETECTION_CLASSES } from '../config/detection.js'
import { fetchDashboard } from '../api/dashboard.js'

// Analytics statistics for the Analytics screen (Task 88 UI, Task 89 wiring),
// from GET /api/dashboard. toStats() is the only place that reads the response,
// so components keep one shape. backend/tests/test_dashboard.py checks every
// `raw.<field>` read here exists in the API response.
//   status: 'loading' | 'success' | 'error'

// Every sub-type in the shared taxonomy, in taxonomy order.
export const ALL_SUBTYPES = DETECTION_CLASSES.flatMap((detection) =>
  detection.subtypes.map((name) => ({ name, detection })),
)

// Share of all attacks, to one decimal place. 0 when there are no attacks.
function toPercent(count, total) {
  return total > 0 ? Math.round((count / total) * 1000) / 10 : 0
}

function toCount(value) {
  return Number.isInteger(value) && value >= 0 ? value : null
}

// Normalises a dashboard response. All 8 sub-types are always listed (missing
// ones count 0) and unknown sub-type names are ignored rather than guessed.
// Values the response doesn't provide stay null and are shown as unavailable.
function toStats(raw) {
  const counted = ALL_SUBTYPES.map((subtype) => ({ ...subtype, count: toCount(raw.countsBySubtype?.[subtype.name]) ?? 0 }))
  const totalAttacks = counted.reduce((sum, subtype) => sum + subtype.count, 0)
  // Attacks counted by class. Without the optional sub-type model on the
  // server an attack has no sub-type, so this can exceed totalAttacks.
  const attacksByClass =
    (toCount(raw.countsByClass?.['Direct Jailbreak']) ?? 0) + (toCount(raw.countsByClass?.['Indirect Injection']) ?? 0)

  return {
    sample: raw.sample === true,
    totalAnalyses: toCount(raw.totalAnalyses),
    totalAttacks,
    attacksWithoutSubtype: Math.max(0, attacksByClass - totalAttacks),
    // Highest count first; equal counts keep taxonomy order (sort is stable).
    subtypes: counted
      .map((subtype) => ({ ...subtype, percent: toPercent(subtype.count, totalAttacks) }))
      .sort((a, b) => b.count - a.count),
    frequency: Array.isArray(raw.attackFrequency) ? raw.attackFrequency.map(toPoint) : null,
    avgResponseTimeMs: typeof raw.avgResponseTimeMs === 'number' ? raw.avgResponseTimeMs : null,
    severity: raw.countsBySeverity && typeof raw.countsBySeverity === 'object' ? raw.countsBySeverity : null,
  }
}

// The API sends one row per calendar day ('2026-12-07'); the chart's x-axis
// reads `point`. Parsed as a local date, so the label never shifts a day.
const DAY_LABEL = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })

function toPoint(row) {
  const [year, month, day] = String(row.day).split('-').map(Number)
  const label = year && month && day ? DAY_LABEL.format(new Date(year, month - 1, day)) : String(row.day)
  return {
    point: label,
    directJailbreak: toCount(row.directJailbreak) ?? 0,
    indirectInjection: toCount(row.indirectInjection) ?? 0,
  }
}

export function useDashboardStats() {
  const [state, setState] = useState({ status: 'loading', stats: null })

  useEffect(() => {
    let active = true
    fetchDashboard()
      .then((raw) => {
        if (active) setState({ status: 'success', stats: toStats(raw) })
      })
      .catch(() => {
        if (active) setState({ status: 'error', stats: null })
      })
    return () => {
      active = false
    }
  }, [])

  return state
}
