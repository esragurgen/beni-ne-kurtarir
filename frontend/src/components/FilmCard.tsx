import type { FilmItem } from '../api/types'
import { tr } from '../locales/tr'

export function FilmCard({ film }: { film: FilmItem }) {
  const details = [tr.results.kinds[film.kind], film.year].filter(Boolean).join(', ')
  return (
    <li className="flex gap-4 rounded-2xl bg-dusk p-4">
      <div className="aspect-2/3 w-24 shrink-0 self-start overflow-hidden rounded-lg bg-haze sm:w-32">
        {film.image_url && <img src={film.image_url} alt="" className="size-full object-cover" />}
      </div>
      <div className="min-w-0">
        <h3 className="text-xl font-bold wrap-break-word">{film.title}</h3>
        <p className="text-sm text-sand">{details}</p>
        {film.overview && <p className="mt-2 line-clamp-5 leading-relaxed">{film.overview}</p>}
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
