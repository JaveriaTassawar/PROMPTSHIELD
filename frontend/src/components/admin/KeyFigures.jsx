function change(current, previous) {
  if (current === previous) return 'Same as the 24 hours before'
  return `${Math.abs(current - previous)} ${current > previous ? 'more' : 'fewer'} than the 24 hours before`
}

// The four numbers an admin checks first, in one band.
function KeyFigures({ users, last24h }) {
  const figures = [
    { label: 'Active now', value: users.activeNow, note: 'Used PromptShield in the last 5 minutes' },
    { label: 'Registered users', value: users.total, note: `${users.newLast24h} new in 24 hours, ${users.deactivated} deactivated` },
    { label: 'Prompts in 24 hours', value: last24h.prompts, note: change(last24h.prompts, last24h.previousPrompts) },
    { label: 'Attacks in 24 hours', value: last24h.attacks, note: change(last24h.attacks, last24h.previousAttacks), danger: last24h.attacks > 0 },
  ]
  return (
    <dl className="glass grid overflow-hidden rounded-card border border-border/80 sm:grid-cols-2 xl:grid-cols-4">
      {figures.map((figure) => (
        <div key={figure.label} className="-mt-px -ml-px flex flex-col border-t border-l border-border/60 p-5">
          <dt className="text-sm text-fg-muted">{figure.label}</dt>
          <dd className={`mt-1 text-4xl font-bold tracking-tight tabular-nums ${figure.danger ? 'text-danger' : 'text-fg'}`}>
            {figure.value.toLocaleString()}
          </dd>
          <dd className="mt-1.5 text-xs text-fg-muted">{figure.note}</dd>
        </div>
      ))}
    </dl>
  )
}

export default KeyFigures
