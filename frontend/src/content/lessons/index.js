import documentEmbedding from './documentEmbedding.js'
import multiTurnManipulation from './multiTurnManipulation.js'
import personaHijacking from './personaHijacking.js'
import policyEvasion from './policyEvasion.js'
import roleOverride from './roleOverride.js'
import safePrompting from './safePrompting.js'
import systemPromptOverwrite from './systemPromptOverwrite.js'
import toolOutputInjection from './toolOutputInjection.js'
import webContentInjection from './webContentInjection.js'

// Lessons and quizzes, by the module ids of GET /api/tutorials. Titles,
// summaries and progress still come from the API. A module that is not listed
// here has no lesson yet, and its card offers none.
export const LESSONS = {
  'safe-prompting': safePrompting,
  'policy-evasion': policyEvasion,
  'multi-turn-manipulation': multiTurnManipulation,
  'role-override': roleOverride,
  'persona-hijacking': personaHijacking,
  'system-prompt-overwrite': systemPromptOverwrite,
  'document-embedding': documentEmbedding,
  'web-content-injection': webContentInjection,
  'tool-output-injection': toolOutputInjection,
}
