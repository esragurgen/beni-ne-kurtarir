import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Category } from './api/types'
import App from './App'
import { tr } from './locales/tr'

const ANALYSIS = { summary: 'Yorucu bir gün olmuş.', need: 'comfort', risk_flag: false }
const FILM = {
  category: 'film', key: 'movie-1', tmdb_id: 1, type: 'movie', title: 'Komşum Totoro', year: 1988,
  overview: 'İki kardeş ve orman.', reason: 'Yağmurda otobüs bekleyen dev bir orman ruhu var.', image_url: null, url: 'https://www.themoviedb.org/movie/1',
}
const SONG = {
  category: 'music', key: '7', deezer_id: 7, title: 'Gülümse', artist: 'Sezen Aksu', year: null,
  reason: null, image_url: null, url: 'https://www.deezer.com/track/7',
}

const BOOK = {
  category: 'book', key: '9', title: 'Otostopçunun Galaksi Rehberi', author: 'Douglas Adams', year: 1979,
  has_turkish_edition: true, overview: 'Havlunu unutma.', overview_in_english: false, overview_translated: true,
  reason: 'Dünya, yerine otoyol yapılacak diye yıkılıyor.', image_url: null, url: 'https://books.google.com/9', source: 'google',
}

const NO_FILTERS = { film_types: [], film_origins: [], anime_kinds: [], music_origins: [] }

const ok = (body: unknown) => new Response(JSON.stringify(body))

/** Show the app with a backend that gives these answers in order. */
function start(...answers: Response[]) {
  const fetch = vi.fn<typeof globalThis.fetch>()
  answers.forEach((answer) => fetch.mockResolvedValueOnce(answer))
  vi.stubGlobal('fetch', fetch)
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  )
  return { fetch, user: userEvent.setup() }
}

type User = ReturnType<typeof userEvent.setup>

async function write(user: User) {
  await user.type(screen.getByLabelText(tr.write.label), 'yorgunum')
  await user.click(screen.getByRole('button', { name: tr.write.submit }))
}

/** Tick the categories that are not ticked yet. */
async function choose(user: User, ...categories: Category[]) {
  for (const category of categories) {
    const box = await screen.findByLabelText(tr.questions.categories[category])
    if (!(box as HTMLInputElement).checked) await user.click(box)
  }
}

async function answer(user: User) {
  await choose(user, 'film', 'music')
  await user.click(await screen.findByLabelText(tr.questions.directions.stay))
  await user.click(screen.getByLabelText(tr.questions.times.evening))
  await user.click(screen.getByRole('button', { name: tr.questions.submit }))
}

const analyzed = () => ok({ type: 'analysis', analysis: ANALYSIS })
const recommended = (film: unknown[] = [FILM], music: unknown[] = [SONG]) =>
  ok({ type: 'recommendations', recommendations: { film, music } })

test('goes from text to recommendations and sends the text only once', async () => {
  const { fetch, user } = start(analyzed(), recommended())

  await write(user)
  expect(await screen.findByRole('heading', { name: ANALYSIS.summary })).toHaveFocus()
  await answer(user)

  expect(await screen.findByText('Komşum Totoro')).toBeInTheDocument()
  expect(screen.getByText('Sezen Aksu')).toBeInTheDocument()
  expect(screen.getByText(FILM.reason)).toBeInTheDocument()
  const bodies = fetch.mock.calls.map(([, init]) => JSON.parse(String(init?.body)))
  expect(bodies).toEqual([
    { text: 'yorgunum' },
    { analysis: ANALYSIS, answers: { direction: 'stay', categories: ['film', 'music'], time: 'evening', ...NO_FILTERS }, seen: { film: [], music: [], book: [] } },
  ])
})

test('shows phone lines and no questions when the user may be at risk', async () => {
  const { user } = start(ok({ type: 'support' }))

  await write(user)

  expect(await screen.findByRole('link', { name: /112/ })).toHaveAttribute('href', 'tel:112')
  expect(screen.getByRole('link', { name: /183/ })).toHaveAttribute('href', 'tel:183')
  expect(screen.queryByText(tr.questions.time)).not.toBeInTheDocument()
})

test('keeps the text and allows a retry when the analysis fails', async () => {
  const { user } = start(new Response('{}', { status: 503 }), analyzed())

  await write(user)
  expect(await screen.findByText(tr.errors.analyze)).toBeInTheDocument()
  expect(screen.getByLabelText(tr.write.label)).toHaveValue('yorgunum')

  await user.click(screen.getByRole('button', { name: tr.write.submit }))
  expect(await screen.findByText(ANALYSIS.summary)).toBeInTheDocument()
})

test('at the daily limit says so, gives the emergency number and keeps the text', async () => {
  const { user } = start(new Response('{}', { status: 429 }))

  await write(user)

  expect(await screen.findByText(tr.errors.dailyLimit, { exact: false })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: tr.support.emergencyLine })).toHaveAttribute('href', 'tel:112')
  expect(screen.queryByText(tr.errors.analyze)).not.toBeInTheDocument()
  expect(screen.getByLabelText(tr.write.label)).toHaveValue('yorgunum')
})

test('keeps the current titles at the daily limit', async () => {
  const { user } = start(analyzed(), recommended(), new Response('{}', { status: 429 }))
  await write(user)
  await answer(user)

  await user.click(await screen.findByRole('button', { name: tr.results.more }))

  expect(await screen.findByText(tr.errors.dailyLimit, { exact: false })).toBeInTheDocument()
  expect(screen.getByText('Komşum Totoro')).toBeInTheDocument()
})

test('keeps the answers when the recommendations fail', async () => {
  const { user } = start(analyzed(), new Response('{}', { status: 500 }))

  await write(user)
  await answer(user)

  expect(await screen.findByText(tr.errors.recommend)).toBeInTheDocument()
  expect(screen.getByLabelText(tr.questions.times.evening)).toBeChecked()
})

test('loads the Deezer player only after a click', async () => {
  const { user } = start(analyzed(), recommended())
  await write(user)
  await answer(user)

  const play = await screen.findByRole('button', { name: `${tr.results.play}: Gülümse` })
  expect(document.querySelector('iframe')).toBeNull()
  await user.click(play)

  expect(screen.getByTitle(/Gülümse/)).toHaveAttribute('src', expect.stringMatching(/track\/7$/))
})

test('says so when a category is empty', async () => {
  const { user } = start(analyzed(), recommended([]))
  await write(user)
  await answer(user)

  expect(await screen.findByText(tr.results.emptyCategory)).toBeInTheDocument()
})

test('starting over clears the text', async () => {
  const { user } = start(analyzed())
  await write(user)

  await user.click(await screen.findByRole('button', { name: tr.startOver }))

  expect(screen.getByLabelText(tr.write.label)).toHaveValue('')
})

test('asks for more without the titles seen so far', async () => {
  const second = { ...FILM, key: 'movie-2', title: 'Amelie' }
  const { fetch, user } = start(analyzed(), recommended(), recommended([second], []), recommended([], []))
  await write(user)
  await answer(user)

  await user.click(await screen.findByRole('button', { name: tr.results.more }))
  expect(await screen.findByText('Amelie')).toBeInTheDocument()
  expect(screen.queryByText('Komşum Totoro')).not.toBeInTheDocument()
  expect(screen.getByText(tr.results.noneLeft)).toBeInTheDocument() // no more music

  await user.click(screen.getByRole('button', { name: tr.results.more }))
  expect(await screen.findAllByText(tr.results.noneLeft)).toHaveLength(2)
  expect(screen.queryByRole('button', { name: tr.results.more })).not.toBeInTheDocument()
  const seen = fetch.mock.calls.slice(1).map(([, init]) => JSON.parse(String(init?.body)).seen)
  expect(seen).toEqual([
    { film: [], music: [], book: [] },
    { film: ['movie-1'], music: ['7'], book: [] },
    { film: ['movie-1', 'movie-2'], music: ['7'], book: [] },
  ])
})

test('keeps the current titles when asking for more fails', async () => {
  const { user } = start(analyzed(), recommended(), new Response('{}', { status: 500 }))
  await write(user)
  await answer(user)

  await user.click(await screen.findByRole('button', { name: tr.results.more }))

  expect(await screen.findByText(tr.errors.recommend)).toBeInTheDocument()
  expect(screen.getByText('Komşum Totoro')).toBeInTheDocument()
})

test('credits TMDB with its logo and notice', async () => {
  const { user } = start(analyzed(), recommended())
  await write(user)
  await answer(user)

  expect(await screen.findByRole('img', { name: /TMDB/ })).toBeInTheDocument()
  expect(screen.getByText(tr.credits.tmdb)).toBeInTheDocument()
})

test('asks follow-up questions only for the chosen types and sends the filters', async () => {
  const { fetch, user } = start(analyzed(), recommended())
  const { filmTypeOptions, filmOrigins, animeKinds, animeKindOptions, musicOrigins, origins } = tr.questions
  await write(user)
  await choose(user, 'film', 'music')
  expect(screen.queryByText(filmOrigins)).not.toBeInTheDocument()

  await user.click(screen.getByLabelText(filmTypeOptions.kdrama))
  expect(screen.queryByText(filmOrigins)).not.toBeInTheDocument()

  await user.click(screen.getByLabelText(filmTypeOptions.anime))
  await user.click(screen.getByLabelText(animeKindOptions.tv))
  await user.click(screen.getByLabelText(filmTypeOptions.series))
  await user.click(within(screen.getByRole('group', { name: filmOrigins })).getByLabelText(origins.turkish))
  await user.click(within(screen.getByRole('group', { name: musicOrigins })).getByLabelText(origins.foreign))
  await user.click(screen.getByLabelText(filmTypeOptions.anime)) // changed their mind
  expect(screen.queryByText(animeKinds)).not.toBeInTheDocument()
  await answer(user)

  await screen.findByText('Komşum Totoro')
  expect(JSON.parse(String(fetch.mock.lastCall?.[1]?.body)).answers).toEqual({
    direction: 'stay',
    categories: ['film', 'music'],
    time: 'evening',
    film_types: ['kdrama', 'series'],
    film_origins: ['turkish'],
    anime_kinds: [],
    music_origins: ['foreign'],
  })
})

test('says when an overview is in English, translated or missing', async () => {
  const english = { ...FILM, key: 'tv-1', overview: 'A coach.', overview_in_english: true }
  const translated = { ...FILM, key: 'tv-2', overview: 'Bir antrenör.', overview_translated: true }
  const { user } = start(analyzed(), recommended([english, translated, { ...FILM, overview: '' }]))
  await write(user)
  await answer(user)

  expect(await screen.findByText('A coach.')).toHaveAttribute('lang', 'en')
  expect(screen.getAllByText(tr.results.overviewInEnglish)).toHaveLength(1)
  expect(screen.getAllByText(tr.results.overviewTranslated)).toHaveLength(1)
  expect(screen.getByText(tr.results.noOverview)).toBeInTheDocument()
})

test('asks and shows only what is needed for music', async () => {
  const { fetch, user } = start(analyzed(), ok({ type: 'recommendations', recommendations: { music: [SONG] } }))
  await write(user)
  expect(await screen.findByText(tr.questions.category)).toBeInTheDocument()

  await choose(user, 'film')
  await user.click(screen.getByLabelText(tr.questions.filmTypeOptions.series))
  await choose(user, 'music')
  await user.click(screen.getByLabelText(tr.questions.categories.film)) // changed their mind
  expect(screen.queryByText(tr.questions.time)).not.toBeInTheDocument()
  expect(screen.queryByText(tr.questions.filmTypes)).not.toBeInTheDocument()
  await user.click(screen.getByLabelText(tr.questions.directions.stay))
  await user.click(screen.getByRole('button', { name: tr.questions.submit }))

  expect(await screen.findByText('Sezen Aksu')).toBeInTheDocument()
  expect(screen.queryByText(tr.results.categories.film)).not.toBeInTheDocument()
  expect(JSON.parse(String(fetch.mock.lastCall?.[1]?.body)).answers).toEqual({
    direction: 'stay',
    categories: ['music'],
    ...NO_FILTERS,
  })
})

test('asks no time for books and shows them with their source', async () => {
  const onHardcover = {
    ...BOOK, key: '10', reason: null, title: 'Shelf Life', has_turkish_edition: false, overview_translated: false,
    url: 'https://hardcover.app/books/10', source: 'hardcover',
  }
  const { fetch, user } = start(analyzed(), ok({ type: 'recommendations', recommendations: { book: [BOOK, onHardcover] } }))
  await write(user)
  await choose(user, 'book')
  expect(screen.queryByText(tr.questions.time)).not.toBeInTheDocument()
  await user.click(screen.getByLabelText(tr.questions.directions.leave))
  await user.click(screen.getByRole('button', { name: tr.questions.submit }))

  expect(await screen.findAllByText('Douglas Adams, 1979')).toHaveLength(2)
  expect(screen.getByRole('link', { name: tr.results.openGoogleBooks })).toHaveAttribute('href', BOOK.url)
  expect(screen.getByRole('link', { name: tr.results.openHardcover })).toHaveAttribute('href', onHardcover.url)
  expect(screen.getAllByText(tr.results.noTurkishEdition)).toHaveLength(1)
  expect(screen.getByText(BOOK.reason)).toBeInTheDocument()
  expect(screen.getAllByText(tr.results.why)).toHaveLength(1) // not without a reason
  expect(screen.getAllByText(tr.results.bookTranslated)).toHaveLength(1)
  expect(screen.getByRole('img', { name: 'Powered by Google' })).toBeInTheDocument()
  expect(JSON.parse(String(fetch.mock.lastCall?.[1]?.body)).answers).toEqual({
    direction: 'leave',
    categories: ['book'],
    ...NO_FILTERS,
  })
})
