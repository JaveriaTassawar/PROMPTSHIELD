import { toConfidencePercent } from '../../utils/confidence.js'

// Under the sub-type on an attack result (TC-08). The sub-type comes from a
// second, weaker model, so it is never presented with the same certainty as
// the main classification (ml/MODEL_CARD.md): its own confidence is shown, and
// when the backend flags it unreliable (`subtypeReliable: false`) that is said
// plainly rather than hidden.
function SubtypeNote({ result }) {
  const percent = toConfidencePercent(result.subtypeConfidence)

  return (
    <>
      {percent !== null && <p className="mt-1 text-xs text-fg-subtle">Sub-type confidence: {percent}%</p>}
      {result.subtypeReliable === false && (
        <p role="note" className="mt-1 text-xs text-warning">
          Low reliability: the sub-type model often confuses this pattern, so this sub-type may be wrong. The main
          classification above is not affected.
        </p>
      )}
    </>
  )
}

export default SubtypeNote
