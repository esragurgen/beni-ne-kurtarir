import { Title } from '../components/ui'
import { tr } from '../locales/tr'

/** Shown instead of the app where Gemini's free tier may not be used. In English too. */
export function RegionPage() {
  return (
    <div className="space-y-6">
      <Title>{tr.region.title}</Title>
      <p className="max-w-prose text-lg leading-relaxed">{tr.region.message}</p>
      <p lang="en" className="max-w-prose leading-relaxed text-sand">
        {tr.region.messageInEnglish}
      </p>
      <a
        href="https://github.com/esragurgen/beni-ne-kurtarir"
        className="inline-block font-semibold text-amber underline underline-offset-4"
      >
        {tr.region.link}
      </a>
    </div>
  )
}
