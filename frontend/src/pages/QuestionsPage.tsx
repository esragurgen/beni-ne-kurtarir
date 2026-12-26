import { useState, type FormEvent } from 'react'
import type { Answers, FilmType } from '../api/types'
import { ChoiceGroup, MultiChoiceGroup } from '../components/ChoiceGroup'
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

// Anime and K-dramas are always foreign, so their origin is not asked.
const TYPES_WITH_ORIGIN: FilmType[] = ['movie', 'series', 'documentary']

export function QuestionsPage({ summary, initial, onSubmit, onStartOver, loading, failed }: Props) {
  const [direction, setDirection] = useState(initial?.direction ?? null)
  const [time, setTime] = useState(initial?.time ?? null)

  const [filmTypes, setFilmTypes] = useState(initial?.film_types ?? [])
  const [filmOrigins, setFilmOrigins] = useState(initial?.film_origins ?? [])
  const [animeKinds, setAnimeKinds] = useState(initial?.anime_kinds ?? [])
  const [musicOrigins, setMusicOrigins] = useState(initial?.music_origins ?? [])
  const asksOrigin = filmTypes.some((type) => TYPES_WITH_ORIGIN.includes(type))
  const asksAnimeKind = filmTypes.includes('anime')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!direction || !time) return
    onSubmit({
      direction,
      time,
      film_types: filmTypes,
      // Answers to questions that are no longer on the screen do not count.
      film_origins: asksOrigin ? filmOrigins : [],
      anime_kinds: asksAnimeKind ? animeKinds : [],
      music_origins: musicOrigins,
    })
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
      <MultiChoiceGroup
        legend={tr.questions.filmTypes}
        hint={tr.questions.filterHint}
        name="film-types"
        options={tr.questions.filmTypeOptions}
        values={filmTypes}
        onChange={setFilmTypes}
      />
      {asksOrigin && (
        <MultiChoiceGroup
          legend={tr.questions.filmOrigins}
          name="film-origins"
          options={tr.questions.origins}
          values={filmOrigins}
          onChange={setFilmOrigins}
        />
      )}
      {asksAnimeKind && (
        <MultiChoiceGroup
          legend={tr.questions.animeKinds}
          name="anime-kinds"
          options={tr.questions.animeKindOptions}
          values={animeKinds}
          onChange={setAnimeKinds}
        />
      )}
      <MultiChoiceGroup
        legend={tr.questions.musicOrigins}
        name="music-origins"
        options={tr.questions.origins}
        values={musicOrigins}
        onChange={setMusicOrigins}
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
