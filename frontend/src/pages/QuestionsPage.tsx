import { useState, type FormEvent } from 'react'
import type { Answers, Category, FilmType } from '../api/types'
import { ChoiceGroup, MultiChoiceGroup } from '../components/ChoiceGroup'
import { RequestError } from '../components/RequestError'
import { PrimaryButton, Status, TextButton, Title } from '../components/ui'
import { tr } from '../locales/tr'

interface Props {
  summary: string
  initial: Answers | null
  onSubmit: (answers: Answers) => void
  onStartOver: () => void
  loading: boolean
  error: Error | null
}

// Anime and K-dramas are always foreign, so their origin is not asked.
const TYPES_WITH_ORIGIN: FilmType[] = ['movie', 'series', 'documentary', 'tv_show']

type Medium = 'watch' | 'listen' | 'both'
const CATEGORIES: Record<Medium, Category[]> = {
  watch: ['film'],
  listen: ['music'],
  both: ['film', 'music'],
}

function mediumOf({ categories }: Answers): Medium {
  if (categories.length !== 1) return 'both'
  return categories[0] === 'film' ? 'watch' : 'listen'
}

export function QuestionsPage({ summary, initial, onSubmit, onStartOver, loading, error }: Props) {
  const [medium, setMedium] = useState(initial && mediumOf(initial))
  const [direction, setDirection] = useState(initial?.direction ?? null)
  const [time, setTime] = useState(initial?.time ?? null)

  const [filmTypes, setFilmTypes] = useState(initial?.film_types ?? [])
  const [filmOrigins, setFilmOrigins] = useState(initial?.film_origins ?? [])
  const [animeKinds, setAnimeKinds] = useState(initial?.anime_kinds ?? [])
  const [musicOrigins, setMusicOrigins] = useState(initial?.music_origins ?? [])
  const watches = medium !== null && medium !== 'listen'
  const listens = medium !== null && medium !== 'watch'
  const asksOrigin = watches && filmTypes.some((type) => TYPES_WITH_ORIGIN.includes(type))
  const asksAnimeKind = watches && filmTypes.includes('anime')

  const isComplete = medium && direction && (time || !watches)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!isComplete) return
    onSubmit({
      direction,
      categories: CATEGORIES[medium],
      ...(watches && time && { time }),
      film_types: watches ? filmTypes : [],
      // Answers to questions that are no longer on the screen do not count.
      film_origins: asksOrigin ? filmOrigins : [],
      anime_kinds: asksAnimeKind ? animeKinds : [],
      music_origins: listens ? musicOrigins : [],
    })
  }
  return (
    <form onSubmit={submit} className="space-y-9">
      <Title>{summary}</Title>
      <ChoiceGroup
        legend={tr.questions.medium}
        name="medium"
        options={tr.questions.mediums}
        value={medium}
        onChange={setMedium}
      />
      <ChoiceGroup
        legend={tr.questions.direction}
        name="direction"
        options={tr.questions.directions}
        value={direction}
        onChange={setDirection}
      />
      {watches && (
        <>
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
        </>
      )}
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
      {listens && (
        <MultiChoiceGroup
          legend={tr.questions.musicOrigins}
          name="music-origins"
          options={tr.questions.origins}
          values={musicOrigins}
          onChange={setMusicOrigins}
        />
      )}
      <div className="flex flex-wrap items-center gap-5">
        <PrimaryButton type="submit" disabled={loading || !isComplete}>
          {tr.questions.submit}
        </PrimaryButton>
        <TextButton onClick={onStartOver}>{tr.startOver}</TextButton>
      </div>
      <Status loading={loading && tr.questions.loading} error={error && <RequestError error={error} message={tr.errors.recommend} />} />
    </form>
  )
}
