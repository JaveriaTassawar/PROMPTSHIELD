import { DETECTION_CLASSES } from './detection.js'

// Learning Hub category filters (Task 87). The modules themselves come from
// GET /api/tutorials since Task 108; each module's `category` is one of the
// class labels below, which backend/tests/test_learning_progress.py checks.

export const LEARNING_CATEGORIES = [
  { id: 'all', label: 'All' },
  ...DETECTION_CLASSES.map((detection) => ({
    id: detection.label,
    label: detection.label === 'Safe' ? 'Safe Prompting' : detection.label,
  })),
]
