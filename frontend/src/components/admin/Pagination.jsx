import Button from '../Button.jsx'

// "21–30 of 128" with Previous and Next. `page` starts at 0.
function Pagination({ label, page, pageSize, total, onChange, disabled = false }) {
  if (total === 0) return null
  const first = page * pageSize + 1
  const last = Math.min(total, first + pageSize - 1)

  return (
    <nav aria-label={label} className="flex flex-wrap items-center justify-between gap-3">
      <p className="text-sm text-fg-muted tabular-nums" aria-live="polite">
        {first}–{last} of {total}
      </p>
      {total > pageSize && (
        <div className="flex gap-2">
          <Button type="button" variant="secondary" className="px-3 py-1.5 text-sm" disabled={disabled || page === 0} onClick={() => onChange(page - 1)}>
            Previous
          </Button>
          <Button type="button" variant="secondary" className="px-3 py-1.5 text-sm" disabled={disabled || last >= total} onClick={() => onChange(page + 1)}>
            Next
          </Button>
        </div>
      )}
    </nav>
  )
}

export default Pagination
