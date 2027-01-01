import personaHijacking from './personaHijacking.js'

// Lessons and quizzes, by the module ids of GET /api/tutorials. Titles,
// summaries and progress still come from the API. A module that is not listed
// here has no lesson yet, and its card offers none.
export const LESSONS = {
  'persona-hijacking': personaHijacking,
}
