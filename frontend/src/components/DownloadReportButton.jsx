import { useState } from 'react'
import Button from './Button.jsx'
import { FileTextIcon } from './icons.jsx'
import { downloadReport } from '../api/report.js'

// "Download report" (Task 109). With promptId: that one analysis; without:
// every analysis on the account. Shows its own failure message, so the page
// around it does not need any error state.
function DownloadReportButton({ promptId = null, label = 'Download report (CSV)', className = '' }) {
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)

  async function handleClick() {
    setBusy(true)
    setFailed(false)
    try {
      await downloadReport(promptId)
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <Button type="button" variant="secondary" loading={busy} onClick={handleClick} className="px-3 py-2 text-sm">
        {!busy && <FileTextIcon className="h-4 w-4" />}
        {busy ? 'Preparing report…' : label}
      </Button>
      {failed && (
        <p role="alert" className="text-xs text-danger">
          The report couldn’t be downloaded. Please try again.
        </p>
      )}
    </div>
  )
}

export default DownloadReportButton
