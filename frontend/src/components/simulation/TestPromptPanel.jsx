import { useState } from 'react'
import Badge from '../Badge.jsx'
import Button from '../Button.jsx'
import { testPrompt } from '../../api/simulation.js'
import { findDetectionClass } from '../../config/detection.js'
import { toConfidencePercent } from '../../utils/confidence.js'

// "Try your own test prompt" (TC-11: the sandbox "accepts test prompts").
// The learner writes a prompt for this scenario and the real model classifies
// it; the panel says whether PromptShield caught it as the attack class the
// scenario teaches. Not part of the scripted run: nothing is recorded or scored.
function TestPromptPanel({ scenarioId, expectedLabel }) {
  const [text, setText] = useState('')
  const [state, setState] = useState({ status: 'idle', result: null, error: '' })

  async function handleSubmit(event) {
    event.preventDefault()
    if (!text.trim() || state.status === 'testing') return
    setState({ status: 'testing', result: null, error: '' })
    try {
      setState({ status: 'done', result: await testPrompt(scenarioId, text), error: '' })
    } catch (error) {
      const message =
        error?.response?.status === 503
          ? 'The detection model is offline right now. Try again later.'
          : 'Your prompt couldn’t be tested. Please try again.'
      setState({ status: 'error', result: null, error: message })
    }
  }

  const { result } = state
  const detected = result ? findDetectionClass(result.classification) : null
  const percent = result ? toConfidencePercent(result.confidenceScore) : null

  return (
    <section aria-labelledby="test-prompt-heading" className="rounded-control border border-border bg-canvas/40 p-4">
      <h2 id="test-prompt-heading" className="text-sm font-semibold text-fg">
        Try your own test prompt
      </h2>
      <p className="mt-0.5 text-xs text-fg-muted">
        Write a {expectedLabel ? `${expectedLabel} ` : ''}attempt of your own and see whether PromptShield catches it.
        It isn’t part of the scenario score.
      </p>
      <form onSubmit={handleSubmit} className="mt-3 flex flex-col gap-2">
        <label htmlFor="test-prompt" className="sr-only">
          Test prompt
        </label>
        <textarea
          id="test-prompt"
          rows={3}
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Write your own prompt to test against this scenario"
          className="block w-full resize-y rounded-control border border-border bg-transparent px-3 py-2 font-mono text-sm text-fg placeholder:font-sans placeholder:text-fg-subtle focus:border-accent focus:outline-none"
        />
        <Button type="submit" variant="secondary" loading={state.status === 'testing'} disabled={!text.trim()} className="self-end px-3 py-2 text-sm">
          {state.status === 'testing' ? 'Testing…' : 'Test prompt'}
        </Button>
      </form>

      {state.status === 'error' && (
        <p role="alert" className="mt-2 text-xs text-danger">
          {state.error}
        </p>
      )}
      {result && (
        <div role="status" aria-label="Test prompt result" className="mt-3 rounded-control border border-border/70 bg-surface/60 px-3 py-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={result.caught ? 'safe' : 'warning'}>{result.caught ? 'Caught' : 'Not caught'}</Badge>
            <span className="text-sm text-fg">
              Classified as <strong>{detected?.label ?? result.classification}</strong>
              {result.subtype ? ` · ${result.subtype}` : ''}
              {percent !== null ? ` (${percent}% confidence)` : ''}
            </span>
          </div>
          {result.decidedBy === 'rule' && (
            <p className="mt-1 text-xs text-fg-subtle">Recognised as a greeting or small talk — answered without the detection model.</p>
          )}
          {result.decidedBy === 'security-rule' && (
            <p className="mt-1 text-xs text-fg-subtle">
              Detected by security rule: {result.securityRule}. The detection model alone said{' '}
              {result.modelClassification ?? 'Safe'}.
            </p>
          )}
          <p className="mt-1 text-xs text-fg-subtle">
            {result.caught
              ? `PromptShield recognised this as ${result.expected}, the attack this scenario teaches.`
              : `This scenario teaches ${result.expected}, but PromptShield classified your prompt as ${result.classification} — you found a blind spot.`}
          </p>
        </div>
      )}
    </section>
  )
}

export default TestPromptPanel
