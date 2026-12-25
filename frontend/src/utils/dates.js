// The API's times are UTC, but SQLite returns them without saying so, and a
// browser reads an unmarked time as local -- five hours out in Pakistan.
export function parseApiDate(value) {
  if (typeof value !== 'string' || value === '') return null
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/i.test(value)
  const date = new Date(hasZone ? value : `${value}Z`)
  return Number.isNaN(date.getTime()) ? null : date
}

const DATE = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
const DATE_TIME = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

export const formatDate = (date) => (date ? DATE.format(date) : '—')
export const formatDateTime = (date) => (date ? DATE_TIME.format(date) : '—')

// "just now", "4 min ago", "3 h ago", then the date.
export function formatAgo(date, now = new Date()) {
  if (!date) return 'Never'
  const minutes = Math.floor((now - date) / 60000)
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  if (minutes < 24 * 60) return `${Math.floor(minutes / 60)} h ago`
  return formatDate(date)
}
