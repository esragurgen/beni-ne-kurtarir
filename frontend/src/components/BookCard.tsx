import type { BookItem } from '../api/types'
import { tr } from '../locales/tr'
import { WhyThis } from './WhyThis'

export function BookCard({ book }: { book: BookItem }) {
  const details = [book.author, book.year].filter(Boolean).join(', ')
  return (
    <li className="flex gap-4 rounded-2xl bg-dusk p-4">
      <div className="aspect-2/3 w-24 shrink-0 self-start overflow-hidden rounded-lg bg-haze sm:w-32">
        {book.image_url && <img src={book.image_url} alt="" className="size-full object-cover" />}
      </div>
      <div className="min-w-0">
        <h3 className="text-xl font-bold wrap-break-word">{book.title}</h3>
        <p className="text-sm text-sand">{details}</p>
        <WhyThis reason={book.reason} />
        {!book.has_turkish_edition && <p className="mt-2 text-sm text-sand">{tr.results.noTurkishEdition}</p>}
        {book.overview_in_english && <p className="mt-2 text-sm text-sand">{tr.results.bookInEnglish}</p>}
        <p lang={book.overview_in_english ? 'en' : undefined} className="mt-2 leading-relaxed">
          {book.overview || tr.results.noBookOverview}
        </p>
        {book.overview_translated && <p className="mt-1 text-sm text-sand">{tr.results.bookTranslated}</p>}
        <a
          href={book.url}
          target="_blank"
          rel="noreferrer"
          className="mt-2 inline-flex min-h-11 items-center font-semibold text-amber underline underline-offset-4"
        >
          {book.source === 'google' ? tr.results.openGoogleBooks : tr.results.openHardcover}
        </a>
      </div>
    </li>
  )
}
