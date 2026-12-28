import { act, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { tr } from '../locales/tr'
import { SLOW_AFTER_MS, Status } from './ui'

afterEach(() => vi.useRealTimers())

test('explains a long wait, but only after a while', () => {
  vi.useFakeTimers()
  const { rerender } = render(<Status loading="Loading" error={false} />)
  expect(screen.queryByText(tr.slow)).not.toBeInTheDocument()

  act(() => vi.advanceTimersByTime(SLOW_AFTER_MS))
  expect(screen.getByText(tr.slow)).toBeInTheDocument()

  rerender(<Status loading={false} error={false} />)
  expect(screen.queryByText(tr.slow)).not.toBeInTheDocument()
})
