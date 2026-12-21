// Page « Analyses » : les phrases que l'appli écrit à partir de la vue du serveur (iretro.analyses-view).
// Logique pure, testée (analyses.test.ts). Vocabulaire du pilote : « analyse », « course », jamais « lot » ni « replay ».
import type { AnalysesViewDoc } from '@/formats/generated';
import { formatNumber, formatTime, MISSING } from './format';

export type AnalysesView = AnalysesViewDoc;
type HistoryRace = AnalysesView['history'][number]['races'][number];

const NBSP = '\u00a0';
const dayMonth = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short' });
const weekdayDayMonth = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' });
const DAY_MS = 24 * 3600 * 1000;

function sameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

/** Espace disque : 1700 → « 1,7 To », 420 → « 420 Go ». */
export function formatDisk(gigabytes: number): string {
  if (!Number.isFinite(gigabytes)) return MISSING;
  return gigabytes >= 1000 ? `${formatNumber(gigabytes / 1000, 1)}${NBSP}To` : `${formatNumber(gigabytes)}${NBSP}Go`;
}

/** Place restante : 812 → « environ 800 courses » (arrondi, c'est une estimation). */
export function formatCapacity(races: number | null): string {
  if (races == null) return MISSING;
  if (races < 20) return `${formatNumber(races)} ${races > 1 ? 'courses' : 'course'}`;
  const step = races >= 200 ? 50 : 10;
  const rounded = Math.round(races / step) * step;
  return `environ${NBSP}${formatNumber(rounded)} courses`;
}

/** Heure d'un instant du serveur : « 1 h 45 », « minuit » à 0 h 00. */
export function formatClock(iso: string | null | undefined): string {
  if (!iso) return MISSING;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return MISSING;
  return date.getHours() === 0 && date.getMinutes() === 0 ? 'minuit' : formatTime(date);
}

/** Heure de lancement choisie (« 00:00 » → « minuit », « 01:00 » → « 1 h »). */
export function formatLaunchTime(time: string): string {
  const [hour, minute] = time.split(':').map(Number);
  if (hour === undefined || minute === undefined || Number.isNaN(hour) || Number.isNaN(minute)) return time;
  if (hour === 0 && minute === 0) return 'minuit';
  return minute === 0 ? `${hour}${NBSP}h` : `${hour}${NBSP}h${NBSP}${String(minute).padStart(2, '0')}`;
}

/** Quand une analyse part : « cette nuit à minuit », « ce soir à 23 h », « demain à 22 h ». */
export function formatNextRun(iso: string | null, now: Date): string {
  if (!iso) return MISSING;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return MISSING;
  const at = formatClock(iso);
  const prefix = date.getHours() < 6 ? 'cette nuit' : sameDay(date, now) ? 'ce soir' : 'demain';
  return `${prefix} à${NBSP}${at}`;
}

/** Quand une course est prête : « dans 6 min » pour ce qui tourne, sinon « vers 1 h 45 ». */
export function formatReadyIn(iso: string, now: Date): string {
  const minutes = Math.max(1, Math.round((new Date(iso).getTime() - now.getTime()) / 60000));
  return minutes < 60 ? `dans${NBSP}${minutes}${NBSP}min` : `vers ${formatClock(iso)}`;
}

/** Jour d'une course : « aujourd’hui », « hier », sinon « ven. 18 déc. ». */
export function formatRaceDay(date: Date, now: Date): string {
  if (sameDay(date, now)) return 'aujourd’hui';
  if (sameDay(date, new Date(now.getTime() - DAY_MS))) return 'hier';
  return weekdayDayMonth.format(date);
}

/** Une course dans la file : « Oulton Park · aujourd’hui 19 h 20 ». */
export function raceLabel(race: { track: string | null; date: string | null }, now: Date): string {
  const name = race.track ?? 'Course';
  if (!race.date) return name;
  const date = new Date(race.date);
  if (Number.isNaN(date.getTime())) return name;
  return `${name} · ${formatRaceDay(date, now)} ${formatTime(date)}`;
}

/** Une nuit de l'historique : « 18 au 19 déc. » (le mois est redit quand il change). */
export function formatNight(night: string): string {
  const start = new Date(`${night}T12:00:00`);
  if (Number.isNaN(start.getTime())) return night;
  const end = new Date(start.getTime() + DAY_MS);
  const startText = start.getMonth() === end.getMonth() ? String(start.getDate()) : dayMonth.format(start);
  return `${startText} au ${dayMonth.format(end)}`;
}

type RunningStep = NonNullable<NonNullable<AnalysesView['running']>['step']>;

/** Les étapes réelles d'une analyse, dites avec les mots du pilote (jamais « replay » ni « lot »). */
const STEPS: Record<RunningStep['id'], string> = {
  archive: 'Copie de la course',
  capture: 'Filmage dans iRacing',
  compression: 'Compression de la vidéo',
  extraction: 'Lecture des données',
  analyse: 'Calcul de l’analyse',
  telemetrie: 'Lecture de la télémétrie',
};

/**
 * L'étape en cours : « Filmage dans iRacing » ; null quand le serveur ne la connaît pas. Pas de « 2 sur 6 » :
 * les étapes n'ont pas la même durée (filmer prend l'essentiel), la barre dit l'avancement.
 */
export function formatStep(step: RunningStep | null | undefined): string | null {
  return step ? STEPS[step.id] : null;
}

const REASONS: Record<string, string> = {
  copy: 'le replay n’a pas pu être copié',
  filming: 'iRacing n’a pas pu filmer la course',
  compression: 'la vidéo n’a pas pu être compressée',
  data: 'les données n’ont pas pu être calculées',
  unknown: 'l’analyse s’est interrompue',
};

/** « 19 h 00 », « 19 h 00 et 21 h 40 », « 19 h 00, 20 h 15 et 21 h 40 ». */
function joinTimes(times: readonly string[]): string {
  return times.length < 2 ? (times[0] ?? '') : `${times.slice(0, -1).join(', ')} et ${times[times.length - 1] ?? ''}`;
}

export interface NightLine {
  text: string;
  failed: boolean;
}

/**
 * Les lignes d'une nuit : les courses prêtes d'un même jour sont dites ensemble
 * (« Oulton Park · ven. 18 déc. 19 h 00 et 21 h 40 : prêtes »), chaque échec en clair avec sa reprise.
 */
export function nightLines(races: readonly HistoryRace[]): NightLine[] {
  const ready = new Map<string, { head: string; times: string[] }>();
  const lines: NightLine[] = [];
  const failures: NightLine[] = [];
  for (const race of races) {
    const date = race.date ? new Date(race.date) : null;
    const valid = date !== null && !Number.isNaN(date.getTime());
    const name = race.track ?? 'Course';
    const head = valid ? `${name} · ${weekdayDayMonth.format(date)}` : name;
    const time = valid ? formatTime(date) : null;
    if (race.status === 'ready') {
      const group = ready.get(head) ?? { head, times: [] };
      if (time) group.times.push(time);
      ready.set(head, group);
    } else {
      const reason = REASONS[race.reason ?? 'unknown'] ?? REASONS['unknown'];
      const outcome = race.will_retry ? 'reprise la nuit suivante' : 'abandonnée après plusieurs essais';
      failures.push({ text: `${head}${time ? ` ${time}` : ''} : échec, ${reason} (${outcome})`, failed: true });
    }
  }
  for (const group of ready.values()) {
    const plural = group.times.length > 1;
    lines.push({ text: `${group.head}${group.times.length ? ` ${joinTimes(group.times)}` : ''} : ${plural ? 'prêtes' : 'prête'}`, failed: false });
  }
  return [...lines, ...failures];
}

/** La question de « Supprimer toutes les analyses » : un clin d'œil voulu par Quentin, la réponse attendue est Hamilton. */
export const RESET_QUESTION = `Pour confirmer, qui a gagné le championnat du monde de F1 2021${NBSP}?`;

/** La réponse tapée, sans tenir compte de la casse ni des espaces (« Lewis Hamilton » aussi) : même règle que le serveur. */
export function isResetAnswer(answer: string): boolean {
  const text = answer.replace(/\s+/g, '').toLowerCase();
  return text === 'hamilton' || text === 'lewishamilton';
}

/**
 * Ce que la suppression fait, en peu de mots : seules les courses encore sur le PC (leur replay) peuvent être refaites,
 * les autres sont gardées telles quelles. 8 → « Les résultats des 8 courses encore sur le PC sont supprimés… ».
 */
export function resetText(count: number): string {
  const races = count > 1 ? `des ${formatNumber(count)} courses encore sur le PC sont supprimés ; elles reviennent` : 'de la course encore sur le PC sont supprimés ; elle revient';
  return `Les résultats et les rétrospectives montées ${races} dans « À analyser ». Les vidéos filmées, les réglages et les autres courses sont gardés.`;
}
