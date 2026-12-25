import Button from '../Button.jsx'
import Spinner from '../Spinner.jsx'
import { ArrowRightIcon } from '../icons.jsx'

// Send next turn / Restart. The learner's own test prompt is TestPromptPanel.
// Send stays focusable while a turn is scanning (aria-disabled, not disabled),
// so keyboard focus is not lost between turns; repeat presses are ignored.
function SessionControls({ scanning, canRestart, onSend, onRestart, sendRef }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between">
        <Button type="button" variant="ghost" onClick={onRestart} disabled={!canRestart || scanning}>
          Restart scenario
        </Button>
        <Button
          ref={sendRef}
          type="button"
          onClick={onSend}
          aria-disabled={scanning}
          className="w-full sm:w-auto sm:min-w-48"
        >
          {scanning ? (
            <>
              <Spinner />
              Scanning turn…
            </>
          ) : (
            <>
              Send next turn
              <ArrowRightIcon className="h-4.5 w-4.5" />
            </>
          )}
        </Button>
      </div>

    </div>
  )
}

export default SessionControls
