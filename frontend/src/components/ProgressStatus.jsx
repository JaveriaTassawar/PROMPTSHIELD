import { CheckIcon } from './icons.jsx'

// "Not started", "In progress" or "Completed" for one lab or module. Shows
// nothing when the status is unknown, rather than guessing one.
function ProgressStatus({ status }) {
  if (!status) return null
  const completed = status.id === 'completed'
  return (
    <span
      className={`flex items-center gap-1 font-mono text-[10px] tracking-widest uppercase ${completed ? 'text-accent' : 'text-fg-subtle'}`}
    >
      {completed && <CheckIcon className="h-3.5 w-3.5" strokeWidth="2.5" />}
      {status.label}
    </span>
  )
}

export default ProgressStatus
