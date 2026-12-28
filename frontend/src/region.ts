/**
 * Gemini's free tier may not be used for people in the European Economic Area, Switzerland
 * or the United Kingdom (https://ai.google.dev/gemini-api/terms). With the paid tier this
 * file and RegionPage can be removed.
 *
 * The browser's time zone is only an estimate of where someone is, but it needs no location
 * service. Turkey's zone is Europe/Istanbul, so "Europe/" alone is not enough.
 */
const RESTRICTED_ZONES = new Set([
  ...[
    'Amsterdam', 'Athens', 'Belfast', 'Berlin', 'Bratislava', 'Brussels', 'Bucharest', 'Budapest',
    'Busingen', 'Copenhagen', 'Dublin', 'Helsinki', 'Lisbon', 'Ljubljana', 'London', 'Luxembourg',
    'Madrid', 'Malta', 'Mariehamn', 'Oslo', 'Paris', 'Prague', 'Riga', 'Rome', 'Sofia', 'Stockholm',
    'Tallinn', 'Vaduz', 'Vienna', 'Vilnius', 'Warsaw', 'Zagreb', 'Zurich',
  ].map((city) => `Europe/${city}`),
  'Asia/Nicosia', 'Asia/Famagusta', 'Arctic/Longyearbyen', 'Africa/Ceuta',
  'Atlantic/Azores', 'Atlantic/Canary', 'Atlantic/Madeira', 'Atlantic/Reykjavik',
  'America/Cayenne', 'America/Guadeloupe', 'America/Martinique', 'Indian/Mayotte', 'Indian/Reunion',
])

export const isRestrictedRegion = () =>
  RESTRICTED_ZONES.has(new Intl.DateTimeFormat().resolvedOptions().timeZone)
