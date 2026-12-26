// The parts of the backend's answers that the screens use (backend/app/schemas).

export interface Analysis {
  summary: string
  // The other fields are only sent back to /recommend as they are.
  [field: string]: unknown
}

export type AnalyzeResponse =
  | { type: 'analysis'; analysis: Analysis }
  | { type: 'support' }

export type Category = 'film' | 'music'
export type Direction = 'stay' | 'leave'
export type TimeBudget = 'short' | 'medium' | 'evening'

export type FilmType = 'movie' | 'series' | 'documentary' | 'tv_show' | 'anime' | 'kdrama'
export type Origin = 'turkish' | 'foreign'
export type TitleKind = 'movie' | 'tv'

export interface Answers {
  direction: Direction
  categories: Category[]
  /** Not asked when the user wants only music. */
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

/** Only the categories the user wants. */
export interface Recommendations {
  film?: FilmItem[]
  music?: MusicItem[]
}

/** Keys of the titles the user has already seen. */
export interface Seen {
  film: string[]
  music: string[]
}

export type RecommendResponse =
  | { type: 'recommendations'; recommendations: Recommendations }
  | { type: 'support' }
