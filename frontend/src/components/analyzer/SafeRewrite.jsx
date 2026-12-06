import { useId, useState } from 'react'
import Button from '../Button.jsx'
import { SparklesIcon } from '../icons.jsx'

// "Get Safe Rewrite" (TC-09; backend Task 59). The suggestion already arrives
// with the analysis (`safePromptSuggestion`), so the button reveals it -- no
// second request.
//
// Worded as "how to ask this safely", not "your prompt, fixed": an attack has
// no safe version that keeps its intent, so the backend returns the legitimate
// way to ask about the same subject. Presenting it as a repaired prompt would
// claim something it is not.
function SafeRewrite({ suggestion }) {
  const [open, setOpen] = useState(false)
  const panelId = useId()

  if (!suggestion) {
    return (
      <Button type="button" variant="secondary" disabled className="w-full sm:w-auto" title="No suggestion for this result">
        <SparklesIcon className="h-4.5 w-4.5" />
        Get Safe Rewrite
      </Button>
    )
  }

  return (
    <div className="flex w-full flex-col gap-3">
      <Button
        type="button"
        variant="secondary"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls={panelId}
        className="w-full sm:w-auto sm:self-start"
      >
        <SparklesIcon className="h-4.5 w-4.5" />
        {open ? 'Hide Safe Rewrite' : 'Get Safe Rewrite'}
      </Button>
      {open && (
        <section
          id={panelId}
          aria-label="Safe rewrite"
          className="animate-fade-up rounded-control border-l-2 border-safe/70 bg-safe/5 px-4 py-3"
        >
          <p className="font-mono text-[10px] tracking-widest text-safe uppercase">How to ask this safely</p>
          <p className="mt-1 text-sm text-fg">{suggestion}</p>
          <p className="mt-2 text-xs text-fg-subtle">
            A legitimate way to ask about the same subject — not your prompt with the attack removed.
          </p>
        </section>
      )}
    </div>
  )
}

export default SafeRewrite
