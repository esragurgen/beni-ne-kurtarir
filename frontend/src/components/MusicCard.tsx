import { useState } from 'react'
import type { MusicItem } from '../api/types'
import { tr } from '../locales/tr'

export function MusicCard({ song }: { song: MusicItem }) {
  // Deezer's player is loaded only after the user asks for it. Its terms allow
  // previews only in this widget.
  const [open, setOpen] = useState(false)
  return (
    <li className="rounded-2xl bg-dusk p-4">
      <div className="flex items-center gap-4">
        <div className="size-20 shrink-0 overflow-hidden rounded-lg bg-haze">
          {song.image_url && <img src={song.image_url} alt="" className="size-full object-cover" />}
        </div>
        <div className="min-w-0">
          <h3 className="text-lg font-bold wrap-break-word">{song.title}</h3>
          <p className="text-sand">{song.artist}</p>
          <div className="flex flex-wrap items-center gap-x-5">
            {!open && (
              <button
                type="button"
                onClick={() => setOpen(true)}
                aria-label={`${tr.results.play}: ${song.title}`}
                className="min-h-11 cursor-pointer font-bold text-amber"
              >
                ▶ {tr.results.play}
              </button>
            )}
            <a
              href={song.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex min-h-11 items-center font-semibold text-sand underline underline-offset-4 hover:text-cream"
            >
              {tr.results.openDeezer}
            </a>
          </div>
        </div>
      </div>
      {open && (
        <iframe
          title={`${tr.results.player}: ${song.title}`}
          src={`https://widget.deezer.com/widget/dark/track/${song.deezer_id}`}
          allow="encrypted-media; clipboard-write"
          className="mt-4 h-40 w-full rounded-lg"
        />
      )}
    </li>
  )
}
