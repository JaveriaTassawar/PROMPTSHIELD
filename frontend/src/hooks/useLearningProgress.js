import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchLearningProgress, fetchTutorials, saveModuleProgress } from '../api/learning.js'
import { findDetectionClass } from '../config/detection.js'

// Learning Hub data (Task 87 UI, Task 108 wiring). Modules come from
// GET /api/tutorials; the signed-in user's progress from
// GET /api/learning-progress, so it follows them to any browser (TC-14).
//
//   { status, modules, completedIds, xp, progressError, saveError, toggleComplete }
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
  const [completedIds, setCompletedIds] = useState([])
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
          setCompletedIds((data.modules ?? []).filter((m) => m.status === 'completed').map((m) => m.module))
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
      const wasComplete = completedIds.includes(id)
      const apply = (complete) =>
        setCompletedIds((prev) => (complete ? [...new Set([...prev, id])] : prev.filter((item) => item !== id)))

      apply(!wasComplete)
      setSaveError('')
      try {
        await saveModuleProgress(id, wasComplete ? 'in_progress' : 'completed')
      } catch {
        apply(wasComplete)
        setSaveError('That change couldn’t be saved. Please try again.')
      } finally {
        saving.current.delete(id)
      }
    },
    [completedIds, progressError],
  )

  return {
    status: state.status,
    modules: state.modules,
    completedIds,
    xp: completedIds.length * state.xpPerModule,
    progressError,
    saveError,
    toggleComplete,
  }
}
