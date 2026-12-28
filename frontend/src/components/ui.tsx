import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { tr } from '../locales/tr'

/** Screen heading. Takes focus when it appears, so screen readers announce it. */
export function Title({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLHeadingElement>(null)
  useEffect(() => ref.current?.focus(), [])
  return (
    <h1 ref={ref} tabIndex={-1} className="text-3xl leading-tight font-bold text-balance sm:text-4xl">
      {children}
    </h1>
  )
}

export function PrimaryButton(props: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      {...props}
      className="min-h-12 cursor-pointer rounded-full bg-amber px-7 py-3 font-bold text-night transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
    />
  )
}

export function TextButton(props: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      {...props}
      className="min-h-11 cursor-pointer font-semibold text-sand underline decoration-haze underline-offset-4 hover:text-cream"
    />
  )
}

export const SLOW_AFTER_MS = 10_000

/** Appears only after a while: most answers come before that. */
function SlowNotice() {
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setVisible(true), SLOW_AFTER_MS)
    return () => clearTimeout(timer)
  }, [])
  return visible && <p className="text-sm text-sand">{tr.slow}</p>
}

/** Tells the user (and screen readers) about waiting and problems. */
export function Status({ loading, error }: { loading: string | false; error: ReactNode }) {
  return (
    <div aria-live="polite" className="min-h-6">
      {loading && <p className="animate-pulse text-sand">{loading}</p>}
      {loading && <SlowNotice />}
      {error && <p className="text-amber">{error}</p>}
    </div>
  )
}
