import { CheckIcon } from '../icons.jsx'

// Marks a module complete, or not complete. The label says what pressing it
// does, so it never reads as a status.
function CompleteButton({ module, completed, onToggle }) {
  return (
    <button
      type="button"
      onClick={() => onToggle(module.id)}
      className={`flex w-full items-center justify-center gap-2 rounded-control border px-3 py-2 text-sm font-medium transition duration-150 ease-snappy ${
        completed
          ? 'border-accent/50 bg-primary/15 text-fg hover:bg-primary/25'
          : 'border-border bg-canvas/50 text-fg-muted hover:border-accent/50 hover:text-fg'
      }`}
    >
      <span
        aria-hidden="true"
        className={`flex h-4 w-4 items-center justify-center rounded border transition-colors ${
          completed ? 'border-accent bg-accent text-canvas' : 'border-fg-subtle'
        }`}
      >
        {completed && <CheckIcon className="h-3 w-3" strokeWidth="3" />}
      </span>
      {completed ? 'Mark as not complete' : 'Mark as complete'}
      <span className="sr-only">: {module.title}</span>
    </button>
  )
}

export default CompleteButton
