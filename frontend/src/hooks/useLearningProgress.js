import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchLearningProgress, fetchTutorials, saveModuleProgress } from '../api/learning.js'
import { findDetectionClass } from '../config/detection.js'

// Learning Hub data (Task 87 UI, Task 108 wiring). Modules come from
// GET /api/tutorials; the signed-in user's progress from
// GET /api/learning-progress, so it follows them to any browser (TC-14).
//
//   { status, modules, statuses, completedCount, xp, progressError, saveError, toggleComplete }
//   statuses: module id -> 'not_started' | 'in_progress' | 'completed'
//   status: 'loading' | 'success' | 'error'   (the tutorials request)
//
// Toggling updates the screen at once and saves in the background; if the
// save fails the change is undone and saveError says so. Un-ticking a module
// sets it back to in_progress -- the user has opened it, just not finished.

// API module -> what TutorialCard renders. `variant` (colour) comes from the
// shared taxonomy, as before.
function toModule(raw) {
  return {
    id: raw.id,
    category: raw.category,
    categoryLabel: raw.categoryLabel,
    variant: findDetectionClass(raw.category)?.variant ?? 'neutral',
    title: raw.title,
    summary: raw.summary,
    practice: raw.practice,
  }
}

export function useLearningProgress() {
  const [state, setState] = useState({ status: 'loading', modules: [], xpPerModule: 0 })
  const [statuses, setStatuses] = useState({})
  const [progressError, setProgressError] = useState('')
  const [saveError, setSaveError] = useState('')
  const saving = useRef(new Set())

  useEffect(() => {
    let active = true

    fetchTutorials()
      .then((data) => {
        if (active) {
          setState({ status: 'success', modules: (data.tutorials ?? []).map(toModule), xpPerModule: data.xpPerModule ?? 0 })
        }
      })
      .catch(() => {
        if (active) setState({ status: 'error', modules: [], xpPerModule: 0 })
      })

    fetchLearningProgress()
      .then((data) => {
        if (active) {
          setStatuses(Object.fromEntries((data.modules ?? []).map((m) => [m.module, m.status])))
        }
      })
      .catch(() => {
        if (active) setProgressError('Your saved progress couldn’t be loaded, so changes can’t be saved right now. Refresh to try again.')
      })

    return () => {
      active = false
    }
  }, [])

  const toggleComplete = useCallback(
    async (id) => {
      if (progressError || saving.current.has(id)) return
      saving.current.add(id)
      const before = statuses[id] ?? 'not_started'
      const after = before === 'completed' ? 'in_progress' : 'completed'
      const apply = (status) => setStatuses((prev) => ({ ...prev, [id]: status }))

      apply(after)
      setSaveError('')
      try {
        await saveModuleProgress(id, after)
      } catch {
        apply(before)
        setSaveError('That change couldn’t be saved. Please try again.')
      } finally {
        saving.current.delete(id)
      }
    },
    [statuses, progressError],
  )

  const completedCount = Object.values(statuses).filter((status) => status === 'completed').length

  return {
    status: state.status,
    modules: state.modules,
    statuses,
    completedCount,
    xp: completedCount * state.xpPerModule,
    progressError,
    saveError,
    toggleComplete,
  }
}
