interface GroupProps<T extends string> {
  legend: string
  hint?: string
  name: string
  options: Record<T, string>
}

interface PillsProps<T extends string> extends GroupProps<T> {
  type: 'radio' | 'checkbox'
  isChecked: (option: T) => boolean
  onToggle: (option: T) => void
}

function Pills<T extends string>({ legend, hint, name, options, type, isChecked, onToggle }: PillsProps<T>) {
  const hintId = `${name}-hint`
  return (
    <fieldset aria-describedby={hint && hintId}>
      <legend className="mb-3 text-lg font-semibold">{legend}</legend>
      {hint && (
        <p id={hintId} className="-mt-2 mb-3 text-sand">
          {hint}
        </p>
      )}
      <div className="flex flex-wrap gap-3">
        {(Object.keys(options) as T[]).map((option) => (
          <label
            key={option}
            className="flex min-h-12 cursor-pointer items-center rounded-full border border-haze px-5 transition-colors hover:border-sand has-checked:border-amber has-checked:bg-amber has-checked:font-bold has-checked:text-night has-focus-visible:outline-2 has-focus-visible:outline-offset-3 has-focus-visible:outline-amber"
          >
            <input
              type={type}
              name={name}
              value={option}
              checked={isChecked(option)}
              onChange={() => onToggle(option)}
              className="sr-only"
            />
            {options[option]}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

/** A question with one answer. */
export function ChoiceGroup<T extends string>({
  value,
  onChange,
  ...group
}: GroupProps<T> & { value: T | null; onChange: (value: T) => void }) {
  return <Pills {...group} type="radio" isChecked={(option) => option === value} onToggle={onChange} />
}

/** A question with any number of answers, also none. */
export function MultiChoiceGroup<T extends string>({
  values,
  onChange,
  ...group
}: GroupProps<T> & { values: T[]; onChange: (values: T[]) => void }) {
  const toggle = (option: T) =>
    onChange(values.includes(option) ? values.filter((value) => value !== option) : [...values, option])
  return <Pills {...group} type="checkbox" isChecked={(option) => values.includes(option)} onToggle={toggle} />
}
