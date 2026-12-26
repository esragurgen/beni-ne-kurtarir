interface Props<T extends string> {
  legend: string
  name: string
  options: Record<T, string>
  value: T | null
  onChange: (value: T) => void
}

/** A question with one answer, built on radio buttons. */
export function ChoiceGroup<T extends string>({ legend, name, options, value, onChange }: Props<T>) {
  return (
    <fieldset>
      <legend className="mb-3 text-lg font-semibold">{legend}</legend>
      <div className="flex flex-wrap gap-3">
        {(Object.keys(options) as T[]).map((option) => (
          <label
            key={option}
            className="flex min-h-12 cursor-pointer items-center rounded-full border border-haze px-5 transition-colors hover:border-sand has-checked:border-amber has-checked:bg-amber has-checked:font-bold has-checked:text-night has-focus-visible:outline-2 has-focus-visible:outline-offset-3 has-focus-visible:outline-amber"
          >
            <input
              type="radio"
              name={name}
              value={option}
              checked={value === option}
              onChange={() => onChange(option)}
              className="sr-only"
            />
            {options[option]}
          </label>
        ))}
      </div>
    </fieldset>
  )
}
