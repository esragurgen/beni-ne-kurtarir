import type { FormEvent } from 'react'
import { RequestError } from '../components/RequestError'
import { PrimaryButton, Status, Title } from '../components/ui'
import { tr } from '../locales/tr'

// Same limit as the backend (MAX_TEXT_LENGTH).
const MAX_TEXT_LENGTH = 2000

interface Props {
  text: string
  onTextChange: (text: string) => void
  onSubmit: () => void
  loading: boolean
  error: Error | null
}

export function WritePage({ text, onTextChange, onSubmit, loading, error }: Props) {
  const submit = (event: FormEvent) => {
    event.preventDefault()
    onSubmit()
  }
  return (
    <form onSubmit={submit} className="space-y-6">
      <div className="space-y-2">
        <Title>{tr.write.title}</Title>
        <p className="text-lg text-sand">{tr.write.subtitle}</p>
      </div>
      <textarea
        aria-label={tr.write.label}
        aria-describedby="privacy"
        placeholder={tr.write.placeholder}
        value={text}
        onChange={(event) => onTextChange(event.target.value)}
        maxLength={MAX_TEXT_LENGTH}
        readOnly={loading}
        rows={7}
        className="w-full resize-y rounded-2xl border border-haze bg-dusk p-5 text-lg leading-relaxed placeholder:text-sand/70"
      />
      <p id="privacy" className="max-w-prose leading-relaxed text-sand">
        {tr.write.privacy}
      </p>
      <div className="flex flex-wrap items-center gap-5">
        <PrimaryButton type="submit" disabled={loading || !text.trim()}>
          {tr.write.submit}
        </PrimaryButton>
        <Status loading={loading && tr.write.loading} error={error && <RequestError error={error} message={tr.errors.analyze} />} />
      </div>
      <p className="max-w-prose text-sm leading-relaxed text-sand">{tr.write.notice}</p>
    </form>
  )
}
