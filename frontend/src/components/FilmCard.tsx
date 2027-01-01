import type { FilmItem } from '../api/types'
import { tr } from '../locales/tr'
import { WhyThis } from './WhyThis'

export function FilmCard({ film }: { film: FilmItem }) {
  const details = [tr.questions.filmTypeOptions[film.type], film.year].filter(Boolean).join(', ')
  return (
    <li className="flex gap-4 rounded-2xl bg-dusk p-4">
      <div className="aspect-2/3 w-24 shrink-0 self-start overflow-hidden rounded-lg bg-haze sm:w-32">
        {film.image_url && <img src={film.image_url} alt="" className="size-full object-cover" />}
      </div>
      <div className="min-w-0">
        <h3 className="text-xl font-bold wrap-break-word">{film.title}</h3>
        <p className="text-sm text-sand">{details}</p>
        <WhyThis reason={film.reason} />
        {film.overview_in_english && <p className="mt-2 text-sm text-sand">{tr.results.overviewInEnglish}</p>}
        <p lang={film.overview_in_english ? 'en' : undefined} className="mt-2 leading-relaxed">
          {film.overview || tr.results.noOverview}
        </p>
        {film.overview_translated && <p className="mt-1 text-sm text-sand">{tr.results.overviewTranslated}</p>}
        <a
          href={film.url}
          target="_blank"
          rel="noreferrer"
          className="mt-2 inline-flex min-h-11 items-center font-semibold text-amber underline underline-offset-4"
        >
          {tr.results.openTmdb}
        </a>
      </div>
    </li>
  )
}
