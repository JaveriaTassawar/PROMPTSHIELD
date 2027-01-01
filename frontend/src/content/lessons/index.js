import documentEmbedding from './documentEmbedding.js'
import personaHijacking from './personaHijacking.js'
import roleOverride from './roleOverride.js'
import safePrompting from './safePrompting.js'
import systemPromptOverwrite from './systemPromptOverwrite.js'

// Lessons and quizzes, by the module ids of GET /api/tutorials. Titles,
// summaries and progress still come from the API. A module that is not listed
// here has no lesson yet, and its card offers none.
export const LESSONS = {
  'safe-prompting': safePrompting,
  'role-override': roleOverride,
  'persona-hijacking': personaHijacking,
  'system-prompt-overwrite': systemPromptOverwrite,
  'document-embedding': documentEmbedding,
}
