// Says whether the figures below are current, and since when.
function LiveIndicator({ updatedAt, stale }) {
  const time = updatedAt?.toLocaleTimeString('en-GB')
  return (
    <p className={`flex items-center gap-2 text-sm ${stale ? 'text-warning' : 'text-fg-muted'}`}>
      <span className="relative flex h-2.5 w-2.5" aria-hidden="true">
        {!stale && updatedAt && <span className="absolute inset-0 animate-ping rounded-full bg-safe/60" />}
        <span className={`relative h-2.5 w-2.5 rounded-full ${stale ? 'bg-warning' : updatedAt ? 'bg-safe' : 'bg-fg-subtle'}`} />
      </span>
      {stale ? `Reconnecting. Last update ${time}` : updatedAt ? `Live, updated ${time}` : 'Connecting'}
    </p>
  )
}

export default LiveIndicator
