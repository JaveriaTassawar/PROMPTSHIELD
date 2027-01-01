import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { displayLabel } from '../../config/detection.js'

// Bottom to top. Colours are the app's own class colours.
const SERIES = [
  { key: 'safe', label: displayLabel('Safe'), color: 'var(--color-safe)' },
  { key: 'directJailbreak', label: 'Direct Jailbreak', color: 'var(--color-danger)' },
  { key: 'indirectInjection', label: 'Indirect Injection', color: 'var(--color-warning)' },
]
const TICK = { fill: 'var(--color-fg-muted)', fontSize: 12 }
const total = (rows, key) => rows.reduce((sum, row) => sum + row[key], 0)

// Analyses over time, stacked by class. Loaded on demand: it brings in recharts.
function ActivityChart({ rows }) {
  return (
    <figure className="flex flex-col gap-3">
      <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-fg-muted" aria-label="Totals for this period">
        {SERIES.map((series) => (
          <li key={series.key} className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: series.color }} aria-hidden="true" />
            {series.label}
            <span className="font-semibold text-fg tabular-nums">{total(rows, series.key)}</span>
          </li>
        ))}
      </ul>
      <div className="h-72" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 8, right: 4, bottom: 0, left: -20 }}>
            <CartesianGrid vertical={false} stroke="var(--color-border)" strokeOpacity={0.6} />
            <XAxis dataKey="label" tick={TICK} tickLine={false} axisLine={{ stroke: 'var(--color-border)' }} minTickGap={24} />
            <YAxis allowDecimals={false} tick={TICK} tickLine={false} axisLine={false} />
            <Tooltip
              cursor={{ fill: 'var(--color-surface-raised)', opacity: 0.6 }}
              contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 8, fontSize: 13 }}
              labelStyle={{ color: 'var(--color-fg)', fontWeight: 600 }}
              itemStyle={{ color: 'var(--color-fg-muted)' }}
            />
            {SERIES.map((series) => (
              <Bar
                key={series.key}
                dataKey={series.key}
                name={series.label}
                stackId="class"
                fill={series.color}
                stroke="var(--color-surface)"
                strokeWidth={1}
                maxBarSize={24}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>Analyses over time</caption>
        <thead>
          <tr>
            <th scope="col">Time</th>
            {SERIES.map((series) => <th key={series.key} scope="col">{series.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label}>
              <th scope="row">{row.label}</th>
              {SERIES.map((series) => <td key={series.key}>{row[series.key]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}

export default ActivityChart
