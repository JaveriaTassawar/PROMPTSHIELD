import { useState } from 'react'
import Alert from '../components/Alert.jsx'
import PageHeader from '../components/PageHeader.jsx'
import PageLoading from '../components/PageLoading.jsx'
import CategoryFilter from '../components/learning/CategoryFilter.jsx'
import LearningProgressSummary from '../components/learning/LearningProgressSummary.jsx'
import TutorialCard from '../components/learning/TutorialCard.jsx'
import { LEARNING_CATEGORIES } from '../config/learningModules.js'
import { PROGRESS_STATUS } from '../config/progress.js'
import { findNavItem } from '../config/navigation.js'
import { LESSONS } from '../content/lessons/index.js'
import { useLearningProgress } from '../hooks/useLearningProgress.js'

const NAV_ITEM = findNavItem('/learning')

// Learning Hub (Task 87 UI, Task 108 wiring): modules from GET /api/tutorials,
// progress and XP saved to the signed-in account via the learning progress API.
function LearningHubPage() {
  const [category, setCategory] = useState('all')
  const { status, modules, statuses, completedCount, xp, progressError, saveError, toggleComplete } = useLearningProgress()

  if (status === 'loading') return <PageLoading label="Loading tutorials…" />

  const counts = Object.fromEntries(
    LEARNING_CATEGORIES.map((item) => [
      item.id,
      item.id === 'all' ? modules.length : modules.filter((module) => module.category === item.id).length,
    ]),
  )
  const visible = category === 'all' ? modules : modules.filter((module) => module.category === category)

  return (
    <div className="flex flex-col gap-6 lg:gap-8">
      <PageHeader
        eyebrow={NAV_ITEM.eyebrow}
        title={NAV_ITEM.label}
        description="Short modules on safe prompting and on every attack pattern PromptShield detects. Mark a module complete once you’ve worked through it."
      >
        <div className="flex flex-col gap-0.5 sm:items-end">
          <p className="font-mono text-[11px] tracking-widest text-fg-muted uppercase">
            Learning progress · <span className="text-accent">{progressError ? 'Unavailable' : 'Saved to your account'}</span>
          </p>
        </div>
      </PageHeader>

      {status === 'error' ? (
        <Alert variant="error">The tutorials couldn’t be loaded. Refresh the page to try again.</Alert>
      ) : (
        <>
          {progressError && <Alert variant="error">{progressError}</Alert>}
          {saveError && <Alert variant="error">{saveError}</Alert>}

          <LearningProgressSummary completed={completedCount} total={modules.length} xp={progressError ? null : xp} />

          <section aria-labelledby="tutorials-heading" className="flex flex-col gap-4">
            <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
              <h2 id="tutorials-heading" className="font-mono text-xs tracking-widest text-fg-subtle uppercase">
                Tutorials
              </h2>
              <CategoryFilter categories={LEARNING_CATEGORIES} selected={category} counts={counts} onChange={setCategory} />
            </div>

            {visible.length === 0 ? (
              <p className="rounded-card border border-dashed border-border px-5 py-8 text-center text-sm text-fg-muted">
                No tutorials in this category yet.
              </p>
            ) : (
              <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {visible.map((module, index) => (
                  <li key={module.id} className="animate-fade-up" style={{ animationDelay: `${index * 50}ms` }}>
                    <TutorialCard module={module} status={PROGRESS_STATUS[statuses[module.id]]} hasLesson={Object.hasOwn(LESSONS, module.id)} onToggle={toggleComplete} />
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  )
}

export default LearningHubPage
