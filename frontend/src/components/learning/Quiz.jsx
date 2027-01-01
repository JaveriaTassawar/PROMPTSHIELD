import { useEffect, useRef, useState } from 'react'
import Badge from '../Badge.jsx'
import Button from '../Button.jsx'
import Card from '../Card.jsx'
import { CheckIcon, XIcon } from '../icons.jsx'

// Multiple-choice questions, one at a time, with the reason after each answer
// and a score at the end. Nothing is sent or saved: leaving the page clears it.
//
// Keyboard: the options are real radio buttons (arrow keys). Focus moves to the
// explanation after an answer, then to the next question, then to the score.
function Quiz({ questions }) {
  const [index, setIndex] = useState(0)
  const [selected, setSelected] = useState(null)
  const [checked, setChecked] = useState(false)
  const [score, setScore] = useState(0)
  const headingRef = useRef(null)
  const feedbackRef = useRef(null)
  const moved = useRef(false)

  const finished = index === questions.length

  // Not on first render: opening the lesson must not jump down to the quiz.
  useEffect(() => {
    if (moved.current) headingRef.current?.focus()
  }, [index])
  useEffect(() => {
    if (checked) feedbackRef.current?.focus()
  }, [checked])

  function goTo(next) {
    moved.current = true
    setSelected(null)
    setChecked(false)
    setIndex(next)
  }

  function check(event) {
    event.preventDefault()
    if (selected === null || checked) return
    if (selected === questions[index].answer) setScore((value) => value + 1)
    setChecked(true)
  }

  function tryAgain() {
    setScore(0)
    goTo(0)
  }

  if (finished) {
    return (
      <Card borderClassName="border-accent/30" className="p-5 sm:p-6">
        <h3 ref={headingRef} tabIndex={-1} className="rounded text-lg font-semibold text-fg">
          Your score: {score} out of {questions.length}
        </h3>
        <p className="mt-1.5 text-sm text-fg-muted">
          {score === questions.length
            ? 'You answered every question correctly.'
            : 'Read the key points again, then have another go.'}{' '}
          Quiz scores are not saved.
        </p>
        <Button variant="secondary" onClick={tryAgain} className="mt-5 w-full sm:w-auto">
          Try again
        </Button>
      </Card>
    )
  }

  const { level, question, options, answer, explanation } = questions[index]
  const right = selected === answer
  const last = index === questions.length - 1

  return (
    <Card className="p-5 sm:p-6">
      <form onSubmit={check}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="font-mono text-xs text-fg-muted">
            Question {index + 1} of {questions.length}
          </p>
          <Badge>{level}</Badge>
        </div>

        <h3 ref={headingRef} id="quiz-question" tabIndex={-1} className="mt-3 rounded text-base font-semibold text-fg">
          {question}
        </h3>
        <div role="radiogroup" aria-labelledby="quiz-question" className="mt-4 flex flex-col gap-2.5">
          {options.map((option, position) => {
            const isAnswer = checked && position === answer
            const isMistake = checked && position === selected && !right
            return (
              <label
                key={option}
                className={`flex items-start gap-3 rounded-control border px-3.5 py-3 text-sm transition-colors duration-150 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent ${
                  isAnswer
                    ? 'border-safe/60 bg-safe/10 text-fg'
                    : isMistake
                      ? 'border-danger/60 bg-danger/10 text-fg'
                      : checked
                        ? 'border-border/70 text-fg-muted'
                        : 'cursor-pointer border-border bg-canvas/50 text-fg hover:border-accent/40 has-checked:border-accent has-checked:bg-primary/15'
                }`}
              >
                <input
                  type="radio"
                  name="quiz-option"
                  value={position}
                  checked={selected === position}
                  disabled={checked}
                  onChange={() => setSelected(position)}
                  className="mt-0.5 h-4 w-4 shrink-0 accent-primary"
                />
                <span className="min-w-0 flex-1">
                  {option}
                  {(isAnswer || isMistake) && (
                    <span className={`mt-1 flex items-center gap-1 text-xs font-semibold ${isAnswer ? 'text-safe' : 'text-danger'}`}>
                      {isAnswer ? <CheckIcon className="h-3.5 w-3.5" strokeWidth="2.5" /> : <XIcon className="h-3.5 w-3.5" />}
                      {isAnswer ? 'Correct answer' : 'Your answer'}
                    </span>
                  )}
                </span>
              </label>
            )
          })}
        </div>

        {checked ? (
          <>
            <div
              ref={feedbackRef}
              tabIndex={-1}
              className={`mt-4 rounded-control border-l-2 px-3.5 py-3 text-sm ${right ? 'border-safe bg-safe/5' : 'border-danger bg-danger/5'}`}
            >
              <p className="font-semibold text-fg">{right ? 'Correct' : 'Not quite'}</p>
              <p className="mt-1 text-fg-muted">{explanation}</p>
            </div>
            {/* The key stops React reusing "Check answer", so Enter cannot press both. */}
            <Button key="next" type="button" onClick={() => goTo(index + 1)} className="mt-5 w-full sm:w-auto">
              {last ? 'See your score' : 'Next question'}
            </Button>
          </>
        ) : (
          <Button key="check" type="submit" disabled={selected === null} className="mt-5 w-full sm:w-auto">
            Check answer
          </Button>
        )}
      </form>
    </Card>
  )
}

export default Quiz
