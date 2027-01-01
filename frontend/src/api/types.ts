// The parts of the backend's answers that the screens use (backend/app/schemas).

export interface Analysis {
  summary: string
  // The other fields are only sent back to /recommend as they are.
  [field: string]: unknown
}

export type AnalyzeResponse =
  | { type: 'analysis'; analysis: Analysis }
  | { type: 'support' }

export type Category = 'film' | 'music' | 'book'
export type Direction = 'stay' | 'leave'
export type TimeBudget = 'short' | 'medium' | 'evening'

export type FilmType = 'movie' | 'series' | 'documentary' | 'tv_show' | 'anime' | 'kdrama'
export type Origin = 'turkish' | 'foreign'
export type TitleKind = 'movie' | 'tv'

export interface Answers {
  direction: Direction
  categories: Category[]
  /** Not asked when the user does not want to watch anything. */
  time?: TimeBudget
  // Filters: an empty list means "no preference".
  film_types: FilmType[]
  film_origins: Origin[]
  anime_kinds: TitleKind[]
  music_origins: Origin[]
}

interface Item {
  /** Identifies the title within its category. */
  key: string
  title: string
  year: number | null
  image_url: string | null
  url: string
  /** "Why this?"; never set for music. */
  reason: string | null
}

export interface FilmItem extends Item {
  category: 'film'
  tmdb_id: number
  type: FilmType
  overview: string
  /** True when there is no Turkish overview. */
  overview_in_english: boolean
  /** True when the overview is a machine translation. */
  overview_translated: boolean
}

export interface MusicItem extends Item {
  category: 'music'
  deezer_id: number
  artist: string
}

export interface BookItem extends Item {
  category: 'book'
  author: string
  /** True when the title is the published Turkish title. */
  has_turkish_edition: boolean
  overview: string
  overview_in_english: boolean
  overview_translated: boolean
  /** Whose page the url is. */
  source: 'google' | 'hardcover'
}

/** Only the categories the user wants. */
export interface Recommendations {
  film?: FilmItem[]
  music?: MusicItem[]
  book?: BookItem[]
}

/** Keys of the titles the user has already seen. */
export type Seen = Record<Category, string[]>

export type RecommendResponse =
  | { type: 'recommendations'; recommendations: Recommendations }
  | { type: 'support' }
