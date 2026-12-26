import { useState, type FormEvent } from 'react'
import type { Answers } from '../api/types'
import { ChoiceGroup } from '../components/ChoiceGroup'
import { PrimaryButton, Status, TextButton, Title } from '../components/ui'
import { tr } from '../locales/tr'

interface Props {
  summary: string
  initial: Answers | null
  onSubmit: (answers: Answers) => void
  onStartOver: () => void
  loading: boolean
  failed: boolean
}

export function QuestionsPage({ summary, initial, onSubmit, onStartOver, loading, failed }: Props) {
  const [direction, setDirection] = useState(initial?.direction ?? null)
  const [time, setTime] = useState(initial?.time ?? null)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (direction && time) onSubmit({ direction, time })
  }
  return (
    <form onSubmit={submit} className="space-y-9">
      <Title>{summary}</Title>
      <ChoiceGroup
        legend={tr.questions.direction}
        name="direction"
        options={tr.questions.directions}
        value={direction}
        onChange={setDirection}
      />
      <ChoiceGroup
        legend={tr.questions.time}
        name="time"
        options={tr.questions.times}
        value={time}
        onChange={setTime}
      />
      <div className="flex flex-wrap items-center gap-5">
        <PrimaryButton type="submit" disabled={loading || !direction || !time}>
          {tr.questions.submit}
        </PrimaryButton>
        <TextButton onClick={onStartOver}>{tr.startOver}</TextButton>
      </div>
      <Status loading={loading && tr.questions.loading} error={failed && tr.errors.recommend} />
    </form>
  )
}
