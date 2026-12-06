// Report downloads (frontend Task 109, backend Task 106).
//
//   GET /api/report/{promptId}  -> CSV of one analysis
//   GET /api/report             -> CSV of all the user's analyses
//
// Fetched through the API client rather than a plain link: the request must
// carry the sign-in token, which a link cannot send. The file is then saved
// under the name the server chose.

import { api } from './client.js'

function filenameFrom(disposition, fallback) {
  const match = /filename="?([^";]+)"?/i.exec(disposition ?? '')
  return match ? match[1] : fallback
}

export async function downloadReport(promptId) {
  const path = promptId == null ? '/api/report' : `/api/report/${encodeURIComponent(promptId)}`
  const response = await api.get(path, { responseType: 'blob' })
  const filename = filenameFrom(response.headers['content-disposition'], 'promptshield-report.csv')

  const url = URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  // Revoked on the next tick: some browsers start the download asynchronously.
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
