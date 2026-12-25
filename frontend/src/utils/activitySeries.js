// Turns the API's hourly UTC counts into chart rows in the admin's own time:
// one per hour for 24h, one per local day for 7d and 30d. Quiet hours and days
// are included as zeros, so gaps in time are never hidden.
const HOUR = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' })
const DAY = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' })
const COUNTS = ['safe', 'directJailbreak', 'indirectInjection']

export function buildActivitySeries(hours, range, now = new Date()) {
  const byHour = range === '24h'
  const length = { '24h': 24, '7d': 7, '30d': 30 }[range]
  const startOf = (date) => {
    const start = new Date(date)
    if (byHour) start.setMinutes(0, 0, 0)
    else start.setHours(0, 0, 0, 0)
    return start
  }

  const rows = new Map()
  for (let back = length - 1; back >= 0; back -= 1) {
    const start = startOf(now)
    if (byHour) start.setHours(start.getHours() - back)
    else start.setDate(start.getDate() - back)
    rows.set(start.getTime(), { label: (byHour ? HOUR : DAY).format(start), safe: 0, directJailbreak: 0, indirectInjection: 0 })
  }
  for (const hour of hours) {
    const row = rows.get(startOf(new Date(hour.hour)).getTime())
    if (row) COUNTS.forEach((name) => { row[name] += hour[name] })
  }
  return [...rows.values()]
}
