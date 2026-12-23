// Mise en forme des valeurs affichées à Quentin, en français, avec le vocabulaire de la spec.
// Toute page passe par ces fonctions : même chiffre, même écriture partout.
import type { Tone } from '@/design/tones';

const NBSP = '\u00a0';
/** Affiché quand une valeur manque (null dans les données). */
export const MISSING = '–';

const decimal = (digits: number) =>
  new Intl.NumberFormat('fr-FR', { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** 0.372 → « 0,37 » (virgule décimale, nombre de décimales fixe). */
export function formatNumber(value: number | null | undefined, digits = 0): string {
  if (value == null || !Number.isFinite(value)) return MISSING;
  return decimal(digits).format(value);
}

/** Temps au tour : 91.842 → « 1:31.842 » (écriture des chronos, point décimal comme dans iRacing). */
export function formatLapTime(seconds: number | null | undefined, digits: 1 | 2 | 3 = 3): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return MISSING;
  const factor = 10 ** digits;
  const total = Math.round(seconds * factor);
  const minutes = Math.floor(total / (60 * factor));
  const rest = (total - minutes * 60 * factor) / factor;
  const restText = rest.toFixed(digits).padStart(digits + 3, '0');
  return `${minutes}:${restText}`;
}

/** Temps d'un secteur : 35.078 → « 35.078 » (au-delà d'une minute, comme un chrono : « 1:02.310 »). */
export function formatSectorTime(seconds: number | null | undefined, digits: 1 | 2 | 3 = 3): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return MISSING;
  const lap = formatLapTime(seconds, digits);
  return lap.startsWith('0:') ? lap.slice(2).replace(/^0(?=\d\.)/, '') : lap;
}

/** Température : 20.1 → « 20° ». Le C ne dit rien de plus que le thermomètre ou la piste à côté. */
export function formatTemperature(celsius: number | null | undefined): string {
  if (celsius == null || !Number.isFinite(celsius)) return MISSING;
  return `${Math.round(celsius)}°`;
}

/** Températures de plusieurs courses : 19.3, 21.2 → « 19–21° » ; une seule valeur si elles s'arrondissent pareil. */
export function formatTemperatureRange(celsius: readonly number[]): string {
  if (celsius.length === 0) return MISSING;
  const low = Math.round(Math.min(...celsius));
  const high = Math.round(Math.max(...celsius));
  return low === high ? formatTemperature(low) : `${low}–${formatTemperature(high)}`;
}

/** Vitesse du vent : 18.4 → « 18 km/h ». */
export function formatWindSpeed(kmh: number | null | undefined): string {
  if (kmh == null || !Number.isFinite(kmh)) return MISSING;
  return `${Math.round(kmh)}${NBSP}km/h`;
}

const WIND_TO = ['vers le nord', 'vers le nord-est', 'vers l’est', 'vers le sud-est', 'vers le sud', 'vers le sud-ouest', 'vers l’ouest', 'vers le nord-ouest'];

/** Où va le vent, dans le sens de la flèche : venu de 303.7 degrés depuis le nord → « vers le sud-est ». */
export function formatWindTo(fromDegrees: number | null | undefined): string {
  if (fromDegrees == null || !Number.isFinite(fromDegrees)) return MISSING;
  return WIND_TO[((Math.round((fromDegrees + 180) / 45) % 8) + 8) % 8] ?? MISSING;
}

/** Part d'un tout : 0.42 → « 42 % » (pour dire une part du tour, jamais un écart de temps). */
export function formatPercent(share: number | null | undefined): string {
  if (share == null || !Number.isFinite(share)) return MISSING;
  return `${Math.round(share * 100)}${NBSP}%`;
}

/** Durée en secondes : 0.372 → « 0,37 s ». Toujours positive : un écart signé s'écrit avec formatGap. */
export function formatSeconds(seconds: number | null | undefined, digits = 2): string {
  if (seconds == null || !Number.isFinite(seconds)) return MISSING;
  return `${decimal(digits).format(Math.abs(seconds))}${NBSP}s`;
}

/**
 * Écart de temps signé, sans mot : 0.37 (temps perdu) → « +0,37 s » ; −0.2 (temps gagné) → « −0,20 s »
 * (vrai signe moins). Le sens se lit aussi à la couleur : l'afficher avec GapText ou `tone={gapTone(…)}`.
 */
export function formatGap(seconds: number | null | undefined, digits = 2): string {
  if (seconds == null || !Number.isFinite(seconds)) return MISSING;
  if (gapTone(seconds, digits) === 'neutral') return formatSeconds(0, digits);
  // Décision de Quentin (20/12) : un signe et un chiffre, jamais « perdu / gagné » en toutes lettres.
  return `${seconds > 0 ? '+' : '\u2212'}${formatSeconds(seconds, digits)}`;
}

/** Couleur d'un écart de temps : rouge s'il est perdu, vert s'il est gagné. */
export function gapTone(seconds: number | null | undefined, digits = 2): Tone {
  if (seconds == null || !Number.isFinite(seconds)) return 'neutral';
  const rounded = Number(seconds.toFixed(digits));
  if (rounded > 0) return 'loss';
  if (rounded < 0) return 'gain';
  return 'neutral';
}

/** Couleur d'un écart qui ne compte qu'à partir de `from` secondes, jugé tel que formatGap l'écrit (0.145 → « +0,15 s » → 0,15). */
export function gapToneFrom(seconds: number | null | undefined, from: number): Tone {
  if (seconds == null || !Number.isFinite(seconds)) return 'neutral';
  // Les données ont trois décimales : arrondir en millièmes entiers d'abord, 0.145 × 100 valant 14,499….
  const written = Math.round(Math.round(Math.abs(seconds) * 1000) / 10) / 100;
  return written < from ? 'neutral' : gapTone(seconds);
}

/** Position en course : 5 → « P5 ». */
export function formatPosition(position: number | null | undefined): string {
  if (position == null || !Number.isFinite(position)) return MISSING;
  return `P${Math.round(position)}`;
}


const dayMonth = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short' });
const dayMonthYear = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' });
const dayMonthLong = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long' });
const dayMonthYearLong = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
const weekdayDay = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: 'numeric' });
const monthOnly = new Intl.DateTimeFormat('fr-FR', { month: 'short' });
const monthYear = new Intl.DateTimeFormat('fr-FR', { month: 'short', year: '2-digit' });
const yearOnly = new Intl.DateTimeFormat('fr-FR', { year: 'numeric' });
const hourMinute = new Intl.DateTimeFormat('fr-FR', { hour: 'numeric', minute: '2-digit' });

export type DateStyle = 'day-month' | 'day-month-year' | 'day-month-long' | 'day-month-year-long' | 'weekday-day' | 'month' | 'month-year' | 'year';

const dateFormats: Record<DateStyle, Intl.DateTimeFormat> = {
  'day-month': dayMonth,
  'day-month-year': dayMonthYear,
  'day-month-long': dayMonthLong,
  'day-month-year-long': dayMonthYearLong,
  'weekday-day': weekdayDay,
  month: monthOnly,
  'month-year': monthYear,
  year: yearOnly,
};

/** Date : « 14 déc. », « lun. 14 », « déc. 26 », « 7 décembre » (styles *-long)… */
export function formatDate(date: Date | number | null | undefined, style: DateStyle = 'day-month'): string {
  if (date == null) return MISSING;
  const value = typeof date === 'number' ? new Date(date) : date;
  if (Number.isNaN(value.getTime())) return MISSING;
  const written = dateFormats[style].format(value);
  return style.endsWith('-long') ? written.replace(/^1 /, '1er ') : written;
}

/** Jour et heure d'une course : « dim. 20 déc., 20 h 41 ». */
export function formatDateTime(date: Date | number | string | null | undefined): string {
  if (date == null) return MISSING;
  const value = date instanceof Date ? date : new Date(date);
  if (Number.isNaN(value.getTime())) return MISSING;
  const day = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' }).format(value);
  return `${day}, ${formatTime(value)}`;
}

/** Heure : « 21 h 40 ». */
export function formatTime(date: Date | number | null | undefined): string {
  if (date == null) return MISSING;
  const value = typeof date === 'number' ? new Date(date) : date;
  if (Number.isNaN(value.getTime())) return MISSING;
  const parts = hourMinute.formatToParts(value);
  const hour = parts.find((p) => p.type === 'hour')?.value ?? '';
  const minute = parts.find((p) => p.type === 'minute')?.value ?? '';
  return `${hour}${NBSP}h${NBSP}${minute}`;
}

/** Durée d'une vidéo : 130 → « 2 min 10 », 45 → « 45 s ». */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return MISSING;
  const total = Math.round(seconds);
  if (total < 60) return `${total}${NBSP}s`;
  const minutes = Math.floor(total / 60);
  const rest = total % 60;
  return rest === 0 ? `${minutes}${NBSP}min` : `${minutes}${NBSP}min${NBSP}${String(rest).padStart(2, '0')}`;
}

/** Nom affiché d'un circuit, le même sur toutes les pages : « Oulton Park Circuit » → « Oulton Park ». */
export function trackLabel(track: string): string;
export function trackLabel(track: string | null | undefined): string | null;
export function trackLabel(track: string | null | undefined): string | null {
  return track?.replace(/ Circuit$/, '') ?? null;
}
