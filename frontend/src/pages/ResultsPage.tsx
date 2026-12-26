import type { ReactNode } from 'react'
import type { Recommendations } from '../api/types'
import tmdbLogo from '../assets/tmdb.svg'
import { FilmCard } from '../components/FilmCard'
import { MusicCard } from '../components/MusicCard'
import { PrimaryButton, Status, TextButton, Title } from '../components/ui'
import { tr } from '../locales/tr'

interface Props {
  recommendations: Recommendations
  /** True after the user asked for more: an empty category then means "no more". */
  isRepeat: boolean
  onMore: () => void
  onChangeAnswers: () => void
  onStartOver: () => void
  loading: boolean
  failed: boolean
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
  failed,
}: Props) {
  const empty = isRepeat ? tr.results.noneLeft : tr.results.emptyCategory
  const hasAny = recommendations.film.length + recommendations.music.length > 0
  return (
    <div className="space-y-10">
      <Title>{tr.results.title}</Title>
      <Category title={tr.results.categories.film} empty={empty}>
        {recommendations.film.map((film) => (
          <FilmCard key={film.key} film={film} />
        ))}
      </Category>
      <Category title={tr.results.categories.music} empty={empty}>
        {recommendations.music.map((song) => (
          <MusicCard key={song.key} song={song} />
        ))}
      </Category>
      <div className="space-y-3">
        {hasAny && (
          <PrimaryButton type="button" onClick={onMore} disabled={loading}>
            {tr.results.more}
          </PrimaryButton>
        )}
        <Status loading={loading && tr.results.loadingMore} error={failed && tr.errors.recommend} />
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
      </footer>
    </div>
  )
}
