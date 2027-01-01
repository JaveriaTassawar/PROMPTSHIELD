import { InfoIcon } from '../icons.jsx'

// A bare command ("Cancel my booking") is fine when the user typed it and an
// attack when it was planted in content. The text alone cannot tell which.
function PlainCommandNote({ result }) {
  if (!result.plainCommand) return null
  return (
    <p role="note" aria-label="Plain command" className="flex gap-2.5 rounded-control border border-border/70 bg-surface/60 p-3 text-sm text-fg-muted">
      <InfoIcon className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
      <span>
        This looks like a plain command. If you typed it yourself, it is probably fine. If it came from an email, web page or tool, do not let an AI act
        on it.
      </span>
    </p>
  )
}

export default PlainCommandNote
