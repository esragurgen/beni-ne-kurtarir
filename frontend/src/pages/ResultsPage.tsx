import type { ReactNode } from 'react'
import type { Recommendations } from '../api/types'
import { FilmCard } from '../components/FilmCard'
import { MusicCard } from '../components/MusicCard'
import { TextButton, Title } from '../components/ui'
import { tr } from '../locales/tr'

interface Props {
  recommendations: Recommendations
  onChangeAnswers: () => void
  onStartOver: () => void
}

function Category({ title, children }: { title: string; children: ReactNode[] }) {
  return (
    <section className="space-y-4">
      <h2 className="text-2xl font-bold">{title}</h2>
      {children.length > 0 ? (
        <ul className="space-y-4">{children}</ul>
      ) : (
        <p className="text-sand">{tr.results.emptyCategory}</p>
      )}
    </section>
  )
}

export function ResultsPage({ recommendations, onChangeAnswers, onStartOver }: Props) {
  return (
    <div className="space-y-10">
      <Title>{tr.results.title}</Title>
      <Category title={tr.results.categories.film}>
        {recommendations.film.map((film) => (
          <FilmCard key={`${film.kind}-${film.tmdb_id}`} film={film} />
        ))}
      </Category>
      <Category title={tr.results.categories.music}>
        {recommendations.music.map((song) => (
          <MusicCard key={song.deezer_id} song={song} />
        ))}
      </Category>
      <div className="flex flex-wrap gap-6">
        <TextButton onClick={onChangeAnswers}>{tr.results.changeAnswers}</TextButton>
        <TextButton onClick={onStartOver}>{tr.startOver}</TextButton>
      </div>
      <footer className="space-y-1 text-sm text-sand">
        <p lang="en">{tr.credits.tmdb}</p>
        <p>{tr.credits.deezer}</p>
      </footer>
    </div>
  )
}
