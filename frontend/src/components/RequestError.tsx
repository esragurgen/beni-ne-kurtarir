import { DailyLimitError } from '../api/client'
import { tr } from '../locales/tr'

/**
 * Says why a request failed.
 *
 * At the daily limit the text is not analyzed, so nobody notices if the user is at risk.
 * That is why the emergency number is always part of that message.
 */
export function RequestError({ error, message }: { error: Error; message: string }) {
  if (!(error instanceof DailyLimitError)) return message
  return (
    <>
      {tr.errors.dailyLimit} {tr.support.emergency}{' '}
      <a href="tel:112" className="font-bold underline underline-offset-4">
        {tr.support.emergencyLine}
      </a>
      .
    </>
  )
}
