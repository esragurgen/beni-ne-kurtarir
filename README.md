# Beni Ne Kurtarır?

[![CI](https://github.com/esragurgen/beni-ne-kurtarir/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/esragurgen/beni-ne-kurtarir/actions/workflows/ci.yml)

*"What will save me?"* is a web app that turns how you feel into something to watch,
listen to or read. You write about your day in your own words. An LLM turns the text into a
structured analysis, and the backend uses it to find real movies, shows, songs and books.

**Live demo:** <https://beni-ne-kurtarir.onrender.com> (after a quiet period the first answer
can take about a minute)

> [!NOTE]
> The interface is in Turkish. This is a personal portfolio project, not a therapy app.

<table>
  <tr>
    <th>1. Write</th>
    <th>2. Answer a few questions</th>
  </tr>
  <tr>
    <td valign="top"><img src=".github/images/write.png" alt="A page that asks how the user is today, with a text box" width="400"></td>
    <td valign="top"><img src=".github/images/questions.png" alt="A summary of the feeling, with questions about the type of content, mood and time" width="400"></td>
  </tr>
  <tr>
    <th>3. Get something to watch</th>
    <th>Or to listen to and read</th>
  </tr>
  <tr>
    <td valign="top"><img src=".github/images/results.png" alt="Two suggested movies with posters and descriptions, one with a sentence that says why" width="400"></td>
    <td valign="top"><img src=".github/images/music-books.png" alt="Four suggested songs with play buttons, and a suggested book with its cover" width="400"></td>
  </tr>
</table>

## Features

- **Free text in, structured analysis out:** emotion, energy, need, topics (for example the
  new year, a breakup or work) and fitting genres.
- **Stay or leave:** the user decides whether to stay in the feeling or get out of it.
- **Movies and shows:** movies, series, documentaries, TV shows, anime and K-dramas,
  filtered by available time and by Turkish or foreign origin.
- **Music:** Turkish or foreign songs the LLM suggests, shown only after their lyrics were
  checked. A Deezer preview plays inside the page.
- **Books:** well-known books by genre, with their Turkish titles when there is a Turkish
  edition.
- **Why this?** A short sentence says what in a movie, show or book fits the user. It is left
  out when there is no real link. Songs have none.
- **More suggestions:** new titles on request, without repeating the ones already shown.
- **Crisis support:** if the text suggests that the user may be at risk, the app shows
  Turkish help lines instead of suggestions.

## How it works

```mermaid
flowchart TD
    A[User's text] --> B[Gemini: structured analysis]
    B -->|possible risk| S[Support page with help lines]
    B --> Q[User's answers: stay or leave, time, filters]
    Q --> R[Rules in code: what to leave out, time limits]
    R --> T[TMDb: movie and TV candidates]
    R --> M[Gemini: suggests songs]
    M --> D[Deezer: finds the songs and their previews]
    D --> L[LRCLIB: lyrics. Gemini: their tone and severe themes]
    L --> K[Rules in code: which tones and themes fit]
    K --> O
    R --> H[Hardcover: most read books of a genre]
    T --> G[Gemini: picks from the numbered candidates]
    H --> G
    G --> O[Up to 4 titles per category]
    O -.-> C[Google Books: covers. Gemini: Turkish descriptions]
```

### Design decisions

- **The LLM never calls an API.** It fills in a fixed schema (Pydantic models and enums).
  The code does every search, and titles suggested by the LLM are checked on TMDb first.
- **Songs are judged by their lyrics, not from memory.** The LLM often remembers a sad song
  as a cheerful one. Songs that cannot be checked are not shown. Lyrics are only read for this
  check; they are never shown, saved or logged.
- **Business rules live in code, not in the prompt.** For example, a tired user who wants
  to leave the feeling gets no horror, thrillers or war films. This makes the rules testable.
- **"Leave" filters, "stay" does not.** When the user wants to leave the feeling, dark
  genres, sad songs and titles that TMDb or Hardcover tags with themes such as suicide or
  grief are left out, and so are songs with such lyrics. When they want to stay in it, no
  theme is left out. Only someone in a good mood never gets sad songs.
- **The app keeps working when a service fails.** If one content API is down, its category is
  empty and the others are still shown. If the LLM cannot pick a movie or book, the best
  candidates that follow the rules are used. Music needs Gemini, Deezer and LRCLIB together.
- **Providers sit behind interfaces.** `LLMProvider` and `ContentProvider` separate the
  pipeline from Gemini and the content APIs.
- **Usage is limited.** Each visitor has a daily number of requests, and all visitors share
  a daily number of LLM requests. When the shared limit is reached, people who already have
  their analysis still get movies and books, without the LLM's choice.
- **The API is stateless.** The client sends the analysis and the answers back, so the
  server needs no session or database. It keeps only the daily counts, book lists and the
  results of song checks, in memory until it restarts.

### Privacy

The app does not store or log the user's text. The text is sent to the Gemini API once, for
the analysis; later steps use only the analysis. IP addresses are kept in memory until the
next day to apply the daily limit. API keys stay in the backend.

The app uses Gemini's free tier. There, Google may use the text to improve its products, and
human reviewers may read it. The app says so before the user writes. Google does not allow
the free tier for users in the European Economic Area, Switzerland and the United Kingdom,
so the site shows a notice there instead, based on the browser's time zone.

## Tech stack

| Part | Technologies |
| --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic v2, httpx, google-genai |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query |
| Quality | pytest, Ruff, mypy (strict), Vitest, Testing Library, ESLint |
| CI/CD | GitHub Actions, Render |
| Containers | Docker, Docker Compose, Nginx |
| External APIs | Google Gemini, TMDb, Deezer, LRCLIB, Hardcover, Google Books |

## Getting started

You need a [Gemini API key](https://aistudio.google.com/) with the name of a Gemini Flash
model, a [TMDb](https://www.themoviedb.org/settings/api) API Read Access Token, a
[Hardcover](https://hardcover.app/account/api) token with the `read:catalog` permission and a
[Google Books](https://developers.google.com/books) API key. Deezer and LRCLIB need no key.

```bash
git clone https://github.com/esragurgen/beni-ne-kurtarir.git
cd beni-ne-kurtarir
cp backend/.env.example backend/.env
```

Fill in the five values in `backend/.env`. Then run the app in one of these two ways.

### With Docker

```bash
docker compose up --build
```

Open <http://localhost:8080>. Nginx serves the built site and forwards `/api` requests to
the backend.

### For development

You need:

- [uv](https://docs.astral.sh/uv/), which also installs Python if needed
- [Node.js](https://nodejs.org/) 24.15 or a newer LTS version

**1. Backend**

```bash
cd backend
uv sync
uv run fastapi dev app/main.py
```

It runs at <http://127.0.0.1:8000>, with interactive API docs at `/docs`.

**2. Frontend**, in a second terminal, from the project folder:

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. The Vite server forwards `/api` requests to the backend.

## Deployment

[`render.yaml`](render.yaml) describes the app for [Render](https://render.com/): the site as
static files and the backend as a Docker container. Render asks for the API keys when the
Blueprint is created. A change on `main` is deployed only after the checks below pass in
GitHub Actions, and a pull request can be merged only when they pass.

## Tests and checks

The tests use fakes and mocks, so they need no API keys and no network.

```bash
# in backend/
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests scripts

# in frontend/
npm test
npm run lint
npm run build
```

## Project structure

```
backend/
  app/
    api/        HTTP routes, no business logic
    pipeline/   the flow: analysis, candidates, selection, translation
    rules/      business rules and sensitive themes
    providers/  TMDb, Deezer, LRCLIB, Hardcover and Google Books clients
    llm/        LLM interface, Gemini implementation, prompts
    schemas/    Pydantic models
  scripts/      manual checks against the real APIs
  tests/
frontend/
  src/
    pages/      write, questions, results, support
    components/
    api/        backend client and types
    locales/    all interface texts
```

## Roadmap

- Podcasts and games
- English interface

## Credits

<img src="frontend/src/assets/tmdb.svg" alt="TMDB logo" width="120">

This product uses the TMDB API but is not endorsed or certified by TMDB. Movie and TV data
and posters come from [TMDB](https://www.themoviedb.org/). Music comes from
[Deezer](https://www.deezer.com/), lyrics for the check from [LRCLIB](https://lrclib.net/);
lyrics belong to their owners. Book data comes from [Hardcover](https://hardcover.app/),
book covers and links from [Google Books](https://books.google.com/).
