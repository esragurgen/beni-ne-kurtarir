import { tr } from '../locales/tr'

/** Why the title was suggested. Nothing when the app, not the LLM, chose it. */
export function WhyThis({ reason }: { reason: string | null }) {
  if (!reason) return null
  return (
    <p className="mt-3 border-l-2 border-amber pl-3 leading-relaxed">
      <span className="block text-sm font-semibold text-amber">{tr.results.why}</span>
      {reason}
    </p>
  )
}
