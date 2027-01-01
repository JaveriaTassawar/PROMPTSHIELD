import { useEffect } from 'react'
import { Link, useParams } from 'react-router-dom'
import Alert from '../components/Alert.jsx'
import Badge from '../components/Badge.jsx'
import PageHeader from '../components/PageHeader.jsx'
import PageLoading from '../components/PageLoading.jsx'
import ProgressStatus from '../components/ProgressStatus.jsx'
import CompleteButton from '../components/learning/CompleteButton.jsx'
import Lesson from '../components/learning/Lesson.jsx'
import Quiz from '../components/learning/Quiz.jsx'
import { PROGRESS_STATUS } from '../config/progress.js'
import { LESSONS } from '../content/lessons/index.js'
import { useLearningProgress } from '../hooks/useLearningProgress.js'

function BackLink() {
  return (
    <Link to="/learning" className="self-start rounded text-sm font-medium text-accent underline-offset-4 transition-colors hover:text-fg hover:underline">
      Back to Learning Hub
    </Link>
  )
}

// One Learning Hub module: the lesson, its sources and a short quiz. Opening it
// or finishing the quiz records nothing; only "Mark as complete" does.
function LearningModulePage() {
  const { moduleId } = useParams()
  const { status, modules, statuses, progressError, saveError, toggleComplete } = useLearningProgress()

  // The card that led here may be far down the previous page.
  useEffect(() => {
    document.documentElement.scrollTop = 0
  }, [moduleId])

  if (status === 'loading') return <PageLoading label="Loading lesson…" />

  const module = modules.find((item) => item.id === moduleId)
  const lesson = Object.hasOwn(LESSONS, moduleId) ? LESSONS[moduleId] : null

  if (status === 'error' || !module || !lesson) {
    return (
      <div className="flex flex-col gap-6">
        {status === 'error' ? (
          <>
            <PageHeader eyebrow="Learning" title="Lesson unavailable" />
            <Alert variant="error">The lesson couldn’t be loaded. Refresh the page to try again.</Alert>
          </>
        ) : (
          <PageHeader eyebrow="Learning" title={module ? module.title : 'Lesson not found'} description={module ? 'This module has no lesson yet.' : 'This lesson doesn’t exist.'} />
        )}
        <BackLink />
      </div>
    )
  }

  const progress = PROGRESS_STATUS[statuses[module.id]]

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 lg:gap-8">
      <BackLink />
      <PageHeader eyebrow="Learning" title={module.title} description={module.summary} />
      <div className="-mt-2 flex flex-wrap items-center gap-3">
        <Badge variant={module.variant}>{module.categoryLabel}</Badge>
        <ProgressStatus status={progress} />
      </div>

      <Lesson lesson={lesson} />

      <section aria-labelledby="sources-heading">
        <h2 id="sources-heading" className="text-sm font-semibold text-fg">
          Sources
        </h2>
        <ul className="mt-2 flex flex-col gap-2 text-sm text-fg-muted">
          {lesson.sources.map((source) => (
            <li key={source.url}>
              <a href={source.url} target="_blank" rel="noreferrer" className="rounded text-accent underline underline-offset-4 hover:text-fg">
                {source.title}
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
              . {source.publisher}.
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="quiz-heading" className="flex flex-col gap-4">
        <h2 id="quiz-heading" className="text-lg font-semibold text-fg">
          Check what you learned
        </h2>
        <Quiz key={module.id} questions={lesson.quiz} />
      </section>

      <div className="flex flex-col gap-3">
        {progressError && <Alert variant="error">{progressError}</Alert>}
        {saveError && <Alert variant="error">{saveError}</Alert>}
        <CompleteButton module={module} completed={progress?.id === 'completed'} onToggle={toggleComplete} />
      </div>
    </div>
  )
}

export default LearningModulePage
