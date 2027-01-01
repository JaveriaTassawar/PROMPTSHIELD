import { Link } from 'react-router-dom'
import Badge from '../Badge.jsx'
import ProgressStatus from '../ProgressStatus.jsx'
import { ArrowRightIcon } from '../icons.jsx'
import CompleteButton from './CompleteButton.jsx'

const ACCENT_BAR = { safe: 'bg-safe', danger: 'bg-danger', warning: 'bg-warning' }

// One tutorial module: where the user is, a link to the lesson if there is one,
// and the button that marks it complete.
function TutorialCard({ module, status, hasLesson, onToggle }) {
  const completed = status?.id === 'completed'
  return (
    <article
      className={`relative flex h-full flex-col overflow-hidden rounded-card border bg-surface/70 p-5 transition-colors duration-200 ${
        completed ? 'border-accent/40' : 'border-border/80'
      }`}
      aria-labelledby={`module-${module.id}-title`}
    >
      <span className={`absolute inset-x-0 top-0 h-0.5 opacity-60 ${ACCENT_BAR[module.variant]}`} aria-hidden="true" />

      <div className="flex items-start justify-between gap-3">
        <Badge variant={module.variant}>{module.categoryLabel}</Badge>
        <ProgressStatus status={status} />
      </div>

      <h3 id={`module-${module.id}-title`} className="mt-3 text-base font-semibold text-fg">
        {module.title}
      </h3>
      <p className="mt-1.5 text-sm text-fg-muted">{module.summary}</p>

      <div className="mt-4 rounded-control border-l-2 border-cyan/70 bg-cyan/5 px-3 py-2">
        <p className="font-mono text-[10px] tracking-widest text-cyan/90 uppercase">{module.practice.label}</p>
        <p className="mt-0.5 text-sm text-fg">{module.practice.text}</p>
      </div>

      <div className="mt-auto pt-4">
        {hasLesson && (
          <Link
            to={`/learning/${module.id}`}
            className="mb-2.5 flex w-full items-center justify-center gap-2 rounded-control bg-linear-to-r from-primary to-indigo px-3 py-2 text-sm font-semibold text-white transition duration-150 ease-snappy hover:shadow-glow"
          >
            Open lesson
            <span className="sr-only">: {module.title}</span>
            <ArrowRightIcon className="h-4 w-4" />
          </Link>
        )}
        <CompleteButton module={module} completed={completed} onToggle={onToggle} />
      </div>
    </article>
  )
}

export default TutorialCard
