import type { ReactNode } from 'react'
import type { Recommendations } from '../api/types'
import tmdbLogo from '../assets/tmdb.svg'
import { BookCard } from '../components/BookCard'
import { FilmCard } from '../components/FilmCard'
import { MusicCard } from '../components/MusicCard'
import { RequestError } from '../components/RequestError'
import { PrimaryButton, Status, TextButton, Title } from '../components/ui'
import { tr } from '../locales/tr'

const POWERED_BY_GOOGLE = 'https://books.google.com/googlebooks/images/poweredby.png'

interface Props {
  recommendations: Recommendations
  /** True after the user asked for more: an empty category then means "no more". */
  isRepeat: boolean
  onMore: () => void
  onChangeAnswers: () => void
  onStartOver: () => void
  loading: boolean
  error: Error | null
}

function Category({ title, empty, children }: { title: string; empty: string; children: ReactNode[] }) {
  return (
    <section className="space-y-4">
      <h2 className="text-2xl font-bold">{title}</h2>
      {children.length > 0 ? (
        <ul className="space-y-4">{children}</ul>
      ) : (
        <p className="text-sand">{empty}</p>
      )}
    </section>
  )
}

export function ResultsPage({
  recommendations,
  isRepeat,
  onMore,
  onChangeAnswers,
  onStartOver,
  loading,
  error,
}: Props) {
  const empty = isRepeat ? tr.results.noneLeft : tr.results.emptyCategory
  const { film, music, book } = recommendations
  const hasAny = Boolean(film?.length || music?.length || book?.length)
  return (
    <div className="space-y-10">
      <Title>{tr.results.title}</Title>
      {film && (
        <Category title={tr.results.categories.film} empty={empty}>
          {film.map((item) => (
            <FilmCard key={item.key} film={item} />
          ))}
        </Category>
      )}
      {music && (
        <Category title={tr.results.categories.music} empty={empty}>
          {music.map((song) => (
            <MusicCard key={song.key} song={song} />
          ))}
        </Category>
      )}
      {book && (
        <div className="space-y-4">
          <Category title={tr.results.categories.book} empty={empty}>
            {book.map((item) => (
              <BookCard key={item.key} book={item} />
            ))}
          </Category>
          {/* Google's terms ask for this logo next to its covers and links. */}
          {book.some((item) => item.source === 'google') && (
            <img src={POWERED_BY_GOOGLE} alt="Powered by Google" className="rounded-md bg-white p-1.5" />
          )}
        </div>
      )}
      <div className="space-y-3">
        {hasAny && (
          <PrimaryButton type="button" onClick={onMore} disabled={loading}>
            {tr.results.more}
          </PrimaryButton>
        )}
        <Status loading={loading && tr.results.loadingMore} error={error && <RequestError error={error} message={tr.errors.recommend} />} />
      </div>
      <div className="flex flex-wrap gap-6">
        <TextButton onClick={onChangeAnswers}>{tr.results.changeAnswers}</TextButton>
        <TextButton onClick={onStartOver}>{tr.startOver}</TextButton>
      </div>
      <footer className="space-y-3 text-sm text-sand">
        {/* TMDB's terms ask for both its logo and this sentence. */}
        <div className="flex items-center gap-4">
          <a href="https://www.themoviedb.org" target="_blank" rel="noreferrer" className="shrink-0">
            <img src={tmdbLogo} alt="The Movie Database (TMDB)" className="h-11" />
          </a>
          <p lang="en">{tr.credits.tmdb}</p>
        </div>
        <p>{tr.credits.deezer}</p>
        <p>{tr.credits.books}</p>
      </footer>
    </div>
  )
}
