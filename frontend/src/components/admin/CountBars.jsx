// Named counts as proportional bars, each with its number.
function CountBars({ title, rows, empty }) {
  const largest = Math.max(...rows.map((row) => row.count), 0)
  return (
    <section aria-label={title} className="flex flex-col gap-3">
      <h3 className="font-semibold text-fg">{title}</h3>
      {largest === 0 ? (
        <p className="text-sm text-fg-muted">{empty}</p>
      ) : (
        <ul className="flex flex-col gap-2.5">
          {rows.map((row) => (
            <li key={row.label} aria-label={`${row.label}: ${row.count}`}>
              <div className="flex justify-between gap-3 text-sm">
                <span className="text-fg-muted">{row.label}</span>
                <span className="font-semibold text-fg tabular-nums">{row.count}</span>
              </div>
              <div className="mt-1 h-1.5 rounded-full bg-surface-raised">
                <div className="h-full rounded-full bg-accent transition-[width] duration-500" style={{ width: `${(row.count / largest) * 100}%` }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default CountBars
