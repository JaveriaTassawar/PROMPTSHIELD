// Labelled native select, styled to match FormField.
function SelectField({ id, label, options, className = '', ...selectProps }) {
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {label}
      </label>
      <select
        id={id}
        className="w-full rounded-control border border-border bg-canvas/60 px-3 py-2.5 text-fg transition duration-150 hover:border-accent/40 focus:border-accent disabled:opacity-60"
        {...selectProps}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value} className="bg-surface text-fg">
            {option.label}
          </option>
        ))}
      </select>
    </div>
  )
}

export default SelectField
