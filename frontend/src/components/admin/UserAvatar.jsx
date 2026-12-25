// Initials, with a green dot when the account was used in the last 5 minutes.
function UserAvatar({ name, activeNow = false }) {
  const words = (name ?? '').trim().split(/\s+/).filter(Boolean)
  const initials = [words[0], words.length > 1 ? words[words.length - 1] : null]
    .map((word) => (word ? [...word][0] : ''))
    .join('')
    .toUpperCase()

  return (
    <span className="relative inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary/25 text-xs font-semibold text-fg" aria-hidden="true">
      {initials || '?'}
      {activeNow && <span className="absolute right-0 bottom-0 h-2.5 w-2.5 rounded-full border-2 border-surface bg-safe" />}
    </span>
  )
}

export default UserAvatar
