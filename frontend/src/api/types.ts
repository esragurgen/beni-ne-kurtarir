// The parts of the backend's answers that the screens use (backend/app/schemas).

export interface Analysis {
  summary: string
  // The other fields are only sent back to /recommend as they are.
  [field: string]: unknown
}

export type AnalyzeResponse =
  | { type: 'analysis'; analysis: Analysis }
  | { type: 'support' }

export type Direction = 'stay' | 'leave'
export type TimeBudget = 'short' | 'medium' | 'evening'

export interface Answers {
  direction: Direction
  time: TimeBudget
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
  kind: 'movie' | 'tv'
  overview: string
}

export interface MusicItem extends Item {
  category: 'music'
  deezer_id: number
  artist: string
}

export interface Recommendations {
  film: FilmItem[]
  music: MusicItem[]
}

/** Keys of the titles the user has already seen. */
export interface Seen {
  film: string[]
  music: string[]
}

export type RecommendResponse =
  | { type: 'recommendations'; recommendations: Recommendations }
  | { type: 'support' }
