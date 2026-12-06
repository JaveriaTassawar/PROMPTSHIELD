import { useEffect, useMemo, useState } from 'react'
import { getAvatarGuidance } from '../api/analysis.js'
import { getGeneralGuidance } from '../config/ariaGuidance.js'

// Guidance for Aria's panel (Task 81 UI, Task 82 wiring).
//
// The built-in general guidance shows at once, so the panel never sits
// empty, and is then replaced by POST /api/avatar-guide. If that request
// fails the general guidance simply stays -- Aria still has something
// correct to say, and the analysis result above is unaffected.
//
// The backend also stores the guidance against the analysis (promptId),
// which is what TC-10 / TC-13 check in the database. It upserts, so the
// double effect React's StrictMode runs in development is harmless.
export function useAriaGuidance(result) {
  const general = useMemo(() => (result ? getGeneralGuidance(result) : null), [result])
  const [fetched, setFetched] = useState({ result: null, guidance: null })

  useEffect(() => {
    if (!result || !general) return undefined
    let cancelled = false

    getAvatarGuidance(result)
      .then((data) => {
        if (!cancelled) setFetched({ result, guidance: toGuidance(data, result) })
      })
      .catch(() => {
        // Keep the general guidance. Nothing to show the user: the panel is
        // still correct, just not from the server.
      })

    return () => {
      cancelled = true
    }
  }, [result, general])

  // Only use a response that belongs to the result on screen, so a slow
  // reply for an earlier analysis can never overwrite the current one.
  return fetched.result === result && fetched.guidance ? fetched.guidance : general
}

// The backend sends keyDefence as a string and scope as 'class' | 'subtype';
// the panel expects { subtype, text } and the name to show. Converted here so
// the panel reads one shape whatever the source.
function toGuidance(data, { classification, subtype }) {
  const keyDefence = data.keyDefence && subtype ? { subtype, text: data.keyDefence } : null
  return {
    source: 'backend',
    scope: keyDefence ? subtype : classification,
    summary: data.summary,
    whyTitle: data.whyTitle,
    why: data.why,
    nextSteps: data.nextSteps ?? [],
    do: data.do ?? [],
    dont: data.dont ?? [],
    keyDefence,
  }
}
