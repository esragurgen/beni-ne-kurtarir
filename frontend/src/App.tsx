import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { analyze, recommend } from './api/client'
import type { Analysis, Answers, Recommendations, Seen } from './api/types'
import { tr } from './locales/tr'
import { QuestionsPage } from './pages/QuestionsPage'
import { RegionPage } from './pages/RegionPage'
import { ResultsPage } from './pages/ResultsPage'
import { SupportPage } from './pages/SupportPage'
import { WritePage } from './pages/WritePage'
import { isRestrictedRegion } from './region'

const NOTHING_SEEN: Seen = { film: [], music: [], book: [] }

/**
 * The whole flow: write, answer a few questions, see the recommendations.
 *
 * The screen follows from the backend's answers. Nothing is stored: a page reload clears everything.
 */
export default function App() {
  const [text, setText] = useState('')
  const [answers, setAnswers] = useState<Answers | null>(null)
  // Kept apart from the request, so they stay on screen while more are loading.
  const [shown, setShown] = useState<Recommendations | null>(null)
  const [seen, setSeen] = useState(NOTHING_SEEN)
  const analysis = useMutation({ mutationFn: analyze, gcTime: 0 })
  const recommendation = useMutation({
    mutationFn: recommend,
    gcTime: 0,
    onSuccess: (response, request) => {
      if (response.type === 'support') return
      const { film = [], music = [], book = [] } = response.recommendations
      setShown(response.recommendations)
      setSeen({
        film: [...request.seen.film, ...film.map((item) => item.key)],
        music: [...request.seen.music, ...music.map((item) => item.key)],
        book: [...request.seen.book, ...book.map((item) => item.key)],
      })
    },
  })

  const startOver = () => {
    setText('')
    setAnswers(null)
    setShown(null)
    setSeen(NOTHING_SEEN)
    analysis.reset()
    recommendation.reset()
  }

  const getRecommendations = (current: Analysis, chosen: Answers) => {
    setAnswers(chosen)
    recommendation.mutate({ analysis: current, answers: chosen, seen })
  }

  const screen = () => {
    if (isRestrictedRegion()) return <RegionPage />
    if (analysis.data?.type === 'support' || recommendation.data?.type === 'support') {
      return <SupportPage onStartOver={startOver} />
    }
    if (analysis.data) {
      const current = analysis.data.analysis
      if (shown && answers) {
        const shownCount = Object.values(shown).flat().length
        const seenCount = Object.values(seen).flat().length
        return (
          <ResultsPage
            key={seenCount} // new titles: start at the top
            recommendations={shown}
            isRepeat={seenCount > shownCount}
            onMore={() => getRecommendations(current, answers)}
            onChangeAnswers={() => {
              setShown(null)
              recommendation.reset()
            }}
            onStartOver={startOver}
            loading={recommendation.isPending}
            error={recommendation.error}
          />
        )
      }
      return (
        <QuestionsPage
          summary={current.summary}
          initial={answers}
          onSubmit={(chosen) => getRecommendations(current, chosen)}
          onStartOver={startOver}
          loading={recommendation.isPending}
          error={recommendation.error}
        />
      )
    }
    return (
      <WritePage
        text={text}
        onTextChange={setText}
        onSubmit={() => analysis.mutate(text)}
        loading={analysis.isPending}
        error={analysis.error}
      />
    )
  }

  return (
    <div className="mx-auto min-h-dvh max-w-2xl px-5 py-8 sm:py-14">
      <header className="mb-10 font-bold text-amber sm:mb-14">{tr.appName}</header>
      <main>{screen()}</main>
    </div>
  )
}
