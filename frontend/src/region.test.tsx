import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import App from './App'
import { tr } from './locales/tr'
import { isRestrictedRegion } from './region'

const resolved = new Intl.DateTimeFormat().resolvedOptions()

function setTimeZone(timeZone: string) {
  vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockReturnValue({ ...resolved, timeZone })
}

afterEach(() => vi.restoreAllMocks())

test.each([
  ['Europe/Istanbul', false],
  ['Asia/Baku', false],
  ['America/New_York', false],
  ['Europe/Berlin', true],
  ['Europe/London', true],
  ['Europe/Zurich', true],
  ['Asia/Nicosia', true],
])('knows whether %s is restricted', (zone, expected) => {
  setTimeZone(zone)
  expect(isRestrictedRegion()).toBe(expected)
})

test('shows a notice instead of the app in a restricted region', () => {
  setTimeZone('Europe/Berlin')
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  )

  expect(screen.getByRole('heading', { name: tr.region.title })).toBeInTheDocument()
  expect(screen.queryByLabelText(tr.write.label)).not.toBeInTheDocument()
})
