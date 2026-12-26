import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { analyze, recommend } from './api/client'
import type { Answers } from './api/types'
import { tr } from './locales/tr'
import { QuestionsPage } from './pages/QuestionsPage'
import { ResultsPage } from './pages/ResultsPage'
import { SupportPage } from './pages/SupportPage'
import { WritePage } from './pages/WritePage'

/**
 * The whole flow: write, answer two questions, see the recommendations.
 *
 * The screen follows from the two backend answers, so it can never disagree
 * with them. Nothing is stored: a page reload clears everything.
 */
export default function App() {
  const [text, setText] = useState('')
  const [answers, setAnswers] = useState<Answers | null>(null)
  const analysis = useMutation({ mutationFn: analyze, gcTime: 0 })
  const recommendation = useMutation({ mutationFn: recommend, gcTime: 0 })

  const startOver = () => {
    setText('')
    setAnswers(null)
    analysis.reset()
    recommendation.reset()
  }

  const screen = () => {
    if (analysis.data?.type === 'support' || recommendation.data?.type === 'support') {
      return <SupportPage onStartOver={startOver} />
    }
    if (recommendation.data) {
      return (
        <ResultsPage
          recommendations={recommendation.data.recommendations}
          onChangeAnswers={recommendation.reset}
          onStartOver={startOver}
        />
      )
    }
    if (analysis.data) {
      const current = analysis.data.analysis
      return (
        <QuestionsPage
          summary={current.summary}
          initial={answers}
          onSubmit={(chosen) => {
            setAnswers(chosen)
            recommendation.mutate({ analysis: current, answers: chosen })
          }}
          onStartOver={startOver}
          loading={recommendation.isPending}
          failed={recommendation.isError}
        />
      )
    }
    return (
      <WritePage
        text={text}
        onTextChange={setText}
        onSubmit={() => analysis.mutate(text)}
        loading={analysis.isPending}
        failed={analysis.isError}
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
