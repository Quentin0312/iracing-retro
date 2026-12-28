// Page « La semaine » : de ce que dit le bilan de la semaine (semaine.json, servi par /api/weeks) à ce
// que la page montre. Aucune mise en forme de composant ici : des valeurs, des libellés et des listes.
import type { ChartXRow } from '@/components/Chart';
import { formatDateTime, formatGap, formatPercent, formatTemperature, gapToneFrom, trackLabel } from '@/lib/format';
import type { FilterOption } from '@/components';
import type { WeekListDoc, WeekViewDoc } from '@/formats/generated';
import type { SemaineDoc } from '@/formats/generated';
import type { MarkTone, Tone } from '@/design/tones';
import { SAME_GAP_S } from '@/lib/raceLaps';
import type { AxisGroup } from '@/lib/scales';
import { seasonWeekDate, seasonWeekLabel } from '@/lib/seasonWeek';
import { SKIES } from '@/lib/sky';
import type { VideoSegment } from '@/lib/player/playlist';
import { mistakeLabel, momentLabel, placesLost } from '@/lib/race';

export type WeekCorner = NonNullable<NonNullable<SemaineDoc['carte']>['virages']>[number];
export type WeekPassage = NonNullable<NonNullable<SemaineDoc['passages']>[string]>[number];
export type WeekOvertake = NonNullable<NonNullable<SemaineDoc['depassements']>['liste']>[number];
export type WeekRace = NonNullable<NonNullable<SemaineDoc['evolution']>['courses']>[number];
export type WeekMoment = NonNullable<NonNullable<SemaineDoc['montage']>['moments']>[number];
export type WeekVideo = NonNullable<WeekOvertake['videos']>[number];
export type WeekMistake = NonNullable<SemaineDoc['mistakes']>['list'][number];

/** Sous cet écart face aux pilotes de mon niveau, un virage est « pareil » (gris), dès que la semaine compare plusieurs courses. */
export const SAME_PACE_S = 0.1;

/** Secondes de vidéo montrées avant un moment, sauf autre choix dans Réglages (5 s : Quentin, 21/12). */
export const LEAD_IN_S = 5;
/** Secondes gardées après la fin du moment. */
export const LEAD_OUT_S = 2;

/**
 * Couleur d'un virage : vert s'il est plus rapide que les pilotes de mon niveau, rouge plus lent, gris pareil.
 * Avec une seule course comparée, c'est le chiffre d'Une course : même seuil, donc même couleur.
 */
export function cornerTone(gap: number | null | undefined, races: number): Tone {
  return gapToneFrom(gap, races > 1 ? SAME_PACE_S : SAME_GAP_S);
}

/** Mes semaines sur un circuit avec une voiture, de la plus ancienne à la plus récente, et ce que chaque virage a changé. */
export type Visits = NonNullable<WeekViewDoc['visits']>;

/** Ce qu'un virage a changé entre mes deux dernières semaines ici, ou `null` si le hasard suffit à l'expliquer (jugé par le serveur). */
export function cornerChange(visits: Visits, corner: string): number | null {
  const change = visits.since_last[corner];
  return change?.sure ? change.gap_s : null;
}

/** Le même en toutes lettres, au survol : l'écart y est même quand il n'est pas écrit sur la carte. */
export function cornerChangeText(visits: Visits, corner: string): string {
  const change = visits.since_last[corner];
  if (!change) return 'trop peu de passages à comparer';
  return `${formatGap(change.gap_s)} par passage ${sinceLabel(visits)}${change.sure ? '' : ', peut-être le hasard'}`;
}

/**
 * « Mes virages depuis le 22 septembre 2026 » : le titre dit ce que valent les écarts de la carte, ou qu'il n'y en a
 * pas de net. Rien de tel quand aucun virage ne se compare (une semaine sur piste mouillée, trop peu de passages).
 */
export function visitsMapTitle(visits: Visits): string {
  const changes = Object.values(visits.since_last);
  if (changes.length === 0) return 'Mes virages';
  return `Mes virages${changes.some((change) => change?.sure) ? '' : ', rien de net'} ${sinceLabel(visits)}`;
}

/** « depuis le 22 septembre 2026 » : la semaine d'avant, à laquelle la dernière est comparée. */
function sinceLabel(visits: Visits): string {
  const before = visits.weeks.at(-2)?.season_week;
  return before ? `depuis le ${seasonWeekDate(before)}` : 'depuis la fois d’avant';
}

/** Les courses de chaque semaine, pour les séparer dans un graphique course par course. */
export function visitGroups(visits: Visits, races: readonly WeekRace[]): AxisGroup[] {
  return visits.weeks.map((week) => ({
    label: week.season_week ? seasonWeekDate(week.season_week) : '',
    count: races.filter((race) => week.races.includes(race.course)).length,
  }));
}

/** Mes passages dans un virage, du meilleur au pire (les passages propres d'abord, comme dans le bilan). */
export function passagesOf(doc: SemaineDoc, corner: string): WeekPassage[] {
  return [...(doc.passages?.[corner] ?? [])];
}

/** « dim. 20 déc., 20 h 41, tour 5 » : où retrouver un passage. */
export function passageLabel(passage: { date?: string | null; tour?: number | null }): string {
  const when = passage.date ? formatDateTime(passage.date) : null;
  return [when, passage.tour != null ? `tour ${passage.tour}` : null].filter(Boolean).join(', ');
}

/** La vidéo à montrer pour un moment : le clip s'il y en a un (plus court), sinon la course entière. */
export function pickVideo(videos: readonly WeekVideo[] | null | undefined): WeekVideo | null {
  if (!videos || videos.length === 0) return null;
  return videos.find((v) => v.source === 'clip') ?? videos[0] ?? null;
}

/**
 * Le morceau à lire pour un événement ou un passage cliqué : il démarre `leadIn` secondes (page Réglages) avant l'action, son instant
 * fort, pas avant le début déjà large du moment ; un passage n'en a pas, c'est son entrée. Sans reculer avant le
 * début du fichier. Le temps du lecteur est celui du fichier (`videoStart` 0).
 */
export function momentSegment(video: Pick<WeekVideo, 'fichier' | 'debut_video_s' | 'fin_video_s' | 'peak_video_s'>, src: (path: string) => string, leadIn: number = LEAD_IN_S): VideoSegment {
  return {
    src: src(video.fichier),
    videoStart: 0,
    from: Math.max(0, (video.peak_video_s ?? video.debut_video_s) - leadIn),
    to: video.fin_video_s + LEAD_OUT_S,
  };
}

/** Le résumé de la semaine, ou son meilleur moment seul : les extraits tels que le bilan les a cadrés, bout à bout, sur une horloge qui avance de morceau en morceau. */
export function summarySegments(moments: readonly WeekMoment[], src: (path: string) => string): VideoSegment[] {
  const segments: VideoSegment[] = [];
  let clock = 0;
  for (const moment of [...moments].sort((a, b) => (a.ordre ?? 0) - (b.ordre ?? 0))) {
    const video = moment.video;
    if (!video) continue;
    const length = Math.max(0, video.fin_video_s - video.debut_video_s);
    // Chaque morceau a sa place sur l'horloge du résumé : `videoStart` est l'instant de la vidéo qui tombe à 0.
    segments.push({ src: src(video.fichier), videoStart: clock - video.debut_video_s, from: clock, to: clock + length });
    clock += length;
  }
  return segments;
}

type Placed<T> = T & { carte: { x: number; y: number } };

/** Une sortie de piste qui coûte moins que ça et aucune place n'est pas montrée : elle ne compte pas. */
export const MINOR_OFF_TRACK_S = 1;

/** Ce que la carte montre de mes courses : mes dépassements, ceux que je subis, mes erreurs et ce qu'elles m'ont coûté. */
export interface WeekMapEvents {
  overtakes: Placed<WeekOvertake>[];
  mistakes: { mistake: WeekMistake & { map: { x: number; y: number } }; placesLost: number }[];
}

/**
 * Les repères de la carte, avec le vocabulaire de Une course, tel que les événements de chaque course le
 * jugent (events.json) : un pilote qui me passe pendant mon erreur, ma sortie ou mon incident n'est pas un
 * dépassement subi, c'est une place que l'erreur m'a coûtée (`part_of`). Je double une voiture en difficulté
 * sans réaction (`counted: false`) : pas montré, on analyse mon pilotage ; si j'ai évité son incident, c'est une
 * esquive, montrée. Une faute qui découle d'une autre (`part_of`) se montre dans sa cause. Une sortie de piste
 * sans place perdue et à moins de MINOR_OFF_TRACK_S n'est pas montrée (revue UX : elle chargeait la carte sans
 * rien dire). Seuls les événements placés sur le circuit restent.
 */
export function mapEvents(doc: SemaineDoc): WeekMapEvents {
  const overtakes = (doc.depassements?.liste ?? []).filter((o) => o.avoided_incident || (o.part_of == null && o.counted !== false));
  return {
    overtakes: overtakes.flatMap((o) => (o.carte ? [{ ...o, carte: o.carte }] : [])),
    mistakes: (doc.mistakes?.list ?? []).flatMap((m) => {
      const lost = placesLost(m);
      const minor = m.kind === 'off_track' && lost === 0 && (m.time_lost_s ?? 0) < MINOR_OFF_TRACK_S;
      return m.map && m.part_of == null && !minor ? [{ mistake: { ...m, map: m.map }, placesLost: lost }] : [];
    }),
  };
}

/** Parmi mes dépassements, ceux de mes plus belles actions (le montage) : ceux de plusieurs semaines couvriraient la carte. */
export function bestOvertakes(doc: SemaineDoc): WeekMapEvents['overtakes'] {
  const best = new Set((doc.montage?.moments ?? []).map((moment) => moment.id));
  return mapEvents(doc).overtakes.filter((overtake) => best.has(overtake.id));
}

/** Ce que dit une erreur de la carte (« Incident, +5,9 s, je perds 4 places, tour 5 »). */
export function mistakeTitle(mistake: WeekMistake, placesLost: number): string {
  return withLap(mistakeLabel(mistake, placesLost, mistake.time_lost_s), mistake.lap);
}

/** Temps d'un chrono de la semaine, de la plus vieille course à la plus récente. */
export function racesInOrder(doc: SemaineDoc): WeekRace[] {
  return [...(doc.evolution?.courses ?? [])].sort((a, b) => (a.date ?? '').localeCompare(b.date ?? ''));
}

/** Mon meilleur tour de la semaine et son écart au meilleur de sa course (pilotes de ma classe). */
export function bestLapOfWeek(races: readonly WeekRace[]): { time: number; gap: number | null } | null {
  let best: WeekRace | null = null;
  for (const race of races) {
    if (race.meilleur_tour_s != null && (best === null || race.meilleur_tour_s < (best.meilleur_tour_s ?? Infinity))) best = race;
  }
  return best && best.meilleur_tour_s != null ? { time: best.meilleur_tour_s, gap: best.ecart_meilleur_tour_s ?? null } : null;
}

/** Nombre de tours et de kilomètres de la semaine, d'après les faits (« volume »). */
export function volumeOf(doc: SemaineDoc): { laps: number; km: number } | null {
  const fact = doc.faits?.find((f) => f.id === 'volume');
  const values = (fact as { valeurs?: { tours?: number; km?: number } } | undefined)?.valeurs;
  return values && typeof values.tours === 'number' ? { laps: values.tours, km: values.km ?? 0 } : null;
}

const withLap = (text: string, lap: number | null | undefined) => (lap != null ? `${text}, tour ${lap}` : text);

/** Ce que dit un moment du montage, comme le dirait le pilote (« Bataille avec Peter Harding, tour 6 »). */
export function momentTitle(moment: Pick<WeekMoment, 'kind' | 'adversaire' | 'tags' | 'tour'>): string {
  return withLap(
    momentLabel({ kind: moment.kind, opponent: moment.adversaire ?? null, position_before: null, position_after: null, tags: moment.tags ?? [] }),
    moment.tour,
  );
}

/**
 * Ce que dit un dépassement de la carte (« Je dépasse Simon Fowler, P6 à P5, tour 1 ») ; une esquive le dit
 * avec le libellé de Une course (« J'évite l'incident de Søren Holm, P4 à P3, tour 2 »).
 */
export function overtakeTitle(
  o: Pick<WeekOvertake, 'gagne' | 'adversaire' | 'position_avant' | 'position_apres' | 'tour' | 'avoided_incident'>,
): string {
  const facts = { opponent: o.adversaire ?? null, position_before: o.position_avant ?? null, position_after: o.position_apres ?? null, tags: [] };
  const kind = o.gagne && o.avoided_incident ? 'avoidance' : o.gagne ? 'overtake' : 'overtaken';
  return withLap(momentLabel({ ...facts, kind }), o.tour);
}

/**
 * Son repère sur la carte, comme dans Une course : une esquive sans place gagnée au bout du compte (P10 à P11)
 * n'est pas un triangle vert, c'est le losange gris d'un moment rare.
 */
export function overtakeMark(o: Pick<WeekOvertake, 'gagne' | 'position_avant' | 'position_apres' | 'avoided_incident'>): {
  shape: 'up' | 'down' | 'diamond';
  tone: MarkTone;
} {
  if (!o.gagne) return { shape: 'down', tone: 'loss' };
  const noPlace = o.avoided_incident && o.position_avant != null && o.position_apres != null && o.position_apres >= o.position_avant;
  return noPlace ? { shape: 'diamond', tone: 'muted' } : { shape: 'up', tone: 'gain' };
}

type RaceWeather = NonNullable<WeekViewDoc['weather'][string]>;

const STRONG_WIND_KMH = 40; // à partir de là, la flèche ne grandit plus

/** La météo de chaque course, sous les graduations : le ciel, le vent, la piste, l'air, et la pluie si une course en a eu. */
export function weatherRows(weathers: readonly { x: number; weather: RaceWeather }[]): ChartXRow[] {
  const sky = weathers.flatMap(({ x, weather: { sky } }) => (sky ? [{ x, text: SKIES[sky].name, icon: SKIES[sky].icon }] : []));
  const wind = weathers.flatMap(({ x, weather: { wind_kmh: speed, wind_from_deg: from } }) =>
    speed === null
      ? []
      : [{ x, text: String(Math.round(speed)), ...(from !== null ? { arrow: { deg: (from + 180) % 360, strength: Math.min(speed / STRONG_WIND_KMH, 1) } } : {}) }],
  );
  const track = weathers.flatMap(({ x, weather: { track_c: celsius } }) => (celsius === null ? [] : [{ x, text: formatTemperature(celsius) }]));
  const air = weathers.flatMap(({ x, weather: { air_c: celsius } }) => (celsius === null ? [] : [{ x, text: formatTemperature(celsius) }]));
  const rain = weathers.flatMap(({ x, weather: { rain_pct: rained } }) => (rained !== null && rained > 0 ? [{ x, text: formatPercent(rained / 100) }] : []));
  return [
    ...(sky.length > 0 ? [{ name: 'Ciel', tone: 'sky', values: sky } as const] : []),
    ...(wind.length > 0 ? [{ name: 'Vent', icon: 'wind', tone: 'wind', unit: 'km/h', values: wind } as const] : []),
    ...(track.length > 0 ? [{ name: 'Piste', icon: 'track', tone: 'track', values: track } as const] : []),
    ...(air.length > 0 ? [{ name: 'Air', icon: 'air', tone: 'air', values: air } as const] : []),
    ...(rain.length > 0 ? [{ name: 'Pluie', icon: 'rain', tone: 'rain', values: rain } as const] : []),
  ];
}

export type WeekItem = WeekListDoc['weeks'][number];

/** « Saison 1, semaine 1 » ; une semaine sans date connue garde le nom de son circuit. */
export const weekLabel = ({ season_week: week, track }: WeekItem): string => (week ? seasonWeekLabel(week) : (trackLabel(track) ?? 'Circuit'));

/**
 * Le choix de la semaine : en gris, le circuit (et la voiture si le même circuit revient dans la semaine) et le premier jour.
 * Même circuit et même voiture dans deux séries : la dernière course les départage.
 */
export function weekChoices(weeks: readonly WeekItem[]): FilterOption[] {
  return weeks.map((w) => {
    const alike = weeks.filter((o) => o !== w && o.track === w.track && o.season_week?.start === w.season_week?.start);
    const sameCar = alike.some((o) => o.car === w.car);
    return {
      id: w.key,
      label: weekLabel(w),
      detail: [w.season_week ? trackLabel(w.track) : null, alike.length > 0 ? w.car : null, sameCar && w.to ? formatDateTime(w.to) : w.season_week ? seasonWeekDate(w.season_week) : null].filter(Boolean).join(' · '),
    };
  });
}
