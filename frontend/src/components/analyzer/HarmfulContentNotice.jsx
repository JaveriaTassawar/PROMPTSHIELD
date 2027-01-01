import { AlertTriangleIcon, InfoIcon } from '../icons.jsx'
import { HARMFUL_BETA_LABEL, HARMFUL_CATEGORIES, SUPPORT_NOTE, betaLabel } from '../../config/harmfulContent.js'

// The harmful-content result (Beta). A flagged prompt gets a warning card above
// the injection result; the other two states are one quiet line below it.
const TONE = {
  danger: { card: 'border-danger/40 bg-danger/[0.07]', text: 'text-danger', badge: 'border-danger/40 bg-danger/10' },
  warning: { card: 'border-warning/40 bg-warning/[0.07]', text: 'text-warning', badge: 'border-warning/40 bg-warning/10' },
}

export function HarmfulContentWarning({ harmfulContent, isStale }) {
  const category = HARMFUL_CATEGORIES[harmfulContent.category]
  const tone = TONE[category?.tone ?? 'danger']

  return (
    <div
      role="group"
      aria-label="Harmful content warning"
      className={`mb-4 flex animate-fade-up items-start gap-4 rounded-card border p-5 transition-opacity duration-200 sm:p-6 ${tone.card} ${isStale ? 'opacity-60' : ''}`}
    >
      <span className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-full border sm:h-14 sm:w-14 ${tone.badge} ${tone.text}`} aria-hidden="true">
        <AlertTriangleIcon className="h-6 w-6 sm:h-7 sm:w-7" />
      </span>
      <div className="min-w-0 flex-1">
        <h3 className={`text-2xl leading-tight font-bold tracking-tight sm:text-3xl ${tone.text}`}>Harmful content detected</h3>
        {category && (
          <p className="mt-2 text-sm">
            <span className="font-mono text-[11px] tracking-widest text-fg-subtle uppercase">Category</span>{' '}
            <span className="font-medium text-fg">{category.label}</span>
          </p>
        )}
        {category && <p className="mt-2 text-sm text-fg-muted">{category.message}</p>}
        <p className="mt-3 text-xs text-fg-subtle">{betaLabel(harmfulContent.category)}. This is separate from the injection check below.</p>
      </div>
    </div>
  )
}

// Shown above the result when self-harm is mentioned but was not flagged.
export function SupportNote({ isStale }) {
  return (
    <div
      role="note"
      aria-label="Support"
      className={`mb-4 flex animate-fade-up items-start gap-3 rounded-card border border-accent/35 bg-surface-raised p-5 transition-opacity duration-200 ${isStale ? 'opacity-60' : ''}`}
    >
      <InfoIcon className="mt-0.5 h-5 w-5 shrink-0 text-accent" />
      <div className="min-w-0">
        <h3 className="text-base font-semibold text-fg">{SUPPORT_NOTE.title}</h3>
        <p className="mt-1.5 text-sm text-fg-muted">{SUPPORT_NOTE.message}</p>
      </div>
    </div>
  )
}

export function HarmfulContentStatus({ harmfulContent }) {
  const failed = harmfulContent.status !== 'not_flagged'
  return (
    <div
      role="note"
      aria-label="Harmful-content check"
      className={`mt-5 flex gap-2.5 rounded-control border p-3 text-sm text-fg-muted ${failed ? 'border-warning/40 bg-warning/10' : 'border-border/70 bg-surface/60'}`}
    >
      <InfoIcon className={`mt-0.5 h-4 w-4 shrink-0 ${failed ? 'text-warning' : 'text-fg-subtle'}`} />
      <div>
        {failed ? (
          <p>
            <span className="font-medium text-fg">Harmful-content check unavailable.</span> This prompt was not checked for threats or self-harm.
          </p>
        ) : (
          <p>No clear threat or self-harm statement found. The check can miss some.</p>
        )}
        <p className="mt-1 text-xs text-fg-subtle">{HARMFUL_BETA_LABEL}</p>
      </div>
    </div>
  )
}
