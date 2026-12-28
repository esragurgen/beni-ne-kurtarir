import type { Analysis, AnalyzeResponse, Answers, RecommendResponse, Seen } from './types'

/** The visitor or the whole site has used up today's requests. */
export class DailyLimitError extends Error {}

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (response.status === 429) throw new DailyLimitError()
  if (!response.ok) throw new Error(`Request failed (${response.status})`)
  return (await response.json()) as T
}

export const analyze = (text: string) => post<AnalyzeResponse>('/analyze', { text })

export const recommend = (request: { analysis: Analysis; answers: Answers; seen: Seen }) =>
  post<RecommendResponse>('/recommend', request)
