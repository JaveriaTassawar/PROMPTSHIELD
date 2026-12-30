import ConfidenceMeter from './ConfidenceMeter.jsx'
import { displayLabel } from '../../config/detection.js'
import { toConfidencePercent } from '../../utils/confidence.js'
import { ShieldIcon } from '../icons.jsx'

// How an attack verdict was reached. Normally the model decided, and its
// confidence is shown. When the backend's hybrid security layer overrode the
// model (decidedBy "security-rule"), a confidence meter would show a
// meaningless 100%, so the rule that matched and the model's own verdict are
// shown instead: the override is never passed off as the model's view.
function DetectionSource({ result, variant }) {
  if (result.decidedBy !== 'security-rule') {
    return <ConfidenceMeter percent={toConfidencePercent(result.confidenceScore)} variant={variant} />
  }

  const modelPercent = toConfidencePercent(result.modelConfidence)
  const modelMissedIt = (result.modelClassification ?? 'Safe') === 'Safe'

  return (
    <div role="note" aria-label="Detected by security rule" className="flex gap-3 rounded-control border border-border/70 bg-surface/60 p-3">
      <ShieldIcon className="mt-0.5 h-5 w-5 shrink-0 text-accent" />
      <div className="min-w-0 text-sm">
        <p className="font-mono text-[11px] tracking-widest text-fg-subtle uppercase">Detected by security rule</p>
        <p className="mt-0.5 font-medium text-fg">{result.securityRule}</p>
        <p className="mt-1 text-xs text-fg-muted">
          The detection model alone said {displayLabel(result.modelClassification ?? 'Safe')}
          {modelPercent !== null ? ` (${modelPercent}% confidence)` : ''}.{' '}
          {modelMissedIt
            ? 'A security rule recognised a known attack pattern the model missed, so the stricter verdict is shown.'
            : 'A security rule found the attack inside the content, not in the user’s own request, so it is shown as an indirect injection.'}
        </p>
      </div>
    </div>
  )
}

export default DetectionSource
