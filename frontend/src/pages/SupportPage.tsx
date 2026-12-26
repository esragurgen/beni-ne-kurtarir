import { TextButton, Title } from '../components/ui'
import { tr } from '../locales/tr'

function Line({ when, label, phone }: { when: string; label: string; phone: string }) {
  return (
    <li>
      <a href={`tel:${phone}`} className="block rounded-2xl border border-haze bg-dusk p-5 hover:border-amber">
        <span className="block text-sand">{when}</span>
        <span className="text-2xl font-bold text-amber">{label}</span>
      </a>
    </li>
  )
}

/** Shown instead of suggestions when the text may mean the user is at risk. */
export function SupportPage({ onStartOver }: { onStartOver: () => void }) {
  return (
    <div className="space-y-7">
      <Title>{tr.support.title}</Title>
      <p className="max-w-prose text-lg leading-relaxed">{tr.support.message}</p>
      <ul className="space-y-4">
        <Line when={tr.support.emergency} label={tr.support.emergencyLine} phone="112" />
        <Line when={tr.support.social} label={tr.support.socialLine} phone="183" />
      </ul>
      <p className="max-w-prose leading-relaxed">{tr.support.friend}</p>
      <TextButton onClick={onStartOver}>{tr.startOver}</TextButton>
    </div>
  )
}
