// Page « La semaine » : de ce que dit le bilan de la semaine (semaine.json, servi par /api/weeks) à ce
// que la page montre. Aucune mise en forme de composant ici : des valeurs, des libellés et des listes.
import type { SemaineDoc } from '@/formats/generated';
import type { Tone } from '@/design/tones';
import { formatDateTime, formatPosition } from '@/lib/format';
import { absorbIntoMistakes, mistakeLabel, momentLabel, type AbsorbableMoment, type VideoSegment } from '@/lib/race';

export type WeekCorner = NonNullable<NonNullable<SemaineDoc['carte']>['virages']>[number];
export type WeekPassage = NonNullable<NonNullable<SemaineDoc['passages']>[string]>[number];
export type WeekOvertake = NonNullable<NonNullable<SemaineDoc['depassements']>['liste']>[number];
export type WeekRace = NonNullable<NonNullable<SemaineDoc['evolution']>['courses']>[number];
export type WeekMoment = NonNullable<NonNullable<SemaineDoc['montage']>['moments']>[number];
export type WeekVideo = NonNullable<WeekOvertake['videos']>[number];
export type WeekMistake = NonNullable<SemaineDoc['mistakes']>['list'][number];

/** Sous cet écart face aux pilotes de mon niveau, un virage est « pareil » (gris), ni vert ni rouge. */
export const SAME_PACE_S = 0.05;

/** Secondes de vidéo montrées avant un moment : on le voit arriver. */
export const LEAD_IN_S = 3;
/** Secondes gardées après la fin du moment. */
export const LEAD_OUT_S = 2;

/** Couleur d'un virage : vert s'il est plus rapide que les pilotes de mon niveau, rouge plus lent, gris pareil. */
export function cornerTone(gap: number | null | undefined): Tone {
  if (gap == null || !Number.isFinite(gap) || Math.abs(gap) < SAME_PACE_S) return 'neutral';
  return gap > 0 ? 'loss' : 'gain';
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
 * Le morceau à lire pour un moment : il démarre quelques secondes avant (décision de Quentin du 20/12),
 * sans reculer avant le début du fichier. Le temps du lecteur est celui du fichier (`videoStart` 0).
 */
export function momentSegment(video: Pick<WeekVideo, 'fichier' | 'debut_video_s' | 'fin_video_s'>, src: (path: string) => string): VideoSegment {
  return {
    src: src(video.fichier),
    videoStart: 0,
    from: Math.max(0, video.debut_video_s - LEAD_IN_S),
    to: video.fin_video_s + LEAD_OUT_S,
  };
}

/** Le résumé de la semaine : les moments du montage bout à bout, sur une horloge qui avance de morceau en morceau. */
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
 * Les repères de la carte, avec le vocabulaire de Une course (même règle, `absorbIntoMistakes`) : un pilote
 * qui me passe pendant mon erreur, ma sortie ou mon incident n'est pas un dépassement subi, c'est une place
 * que l'erreur m'a coûtée. Je double une voiture en difficulté (« erreur_adverse ») : pas montré, on analyse
 * mon pilotage, sauf si j'ai évité son incident (esquive). Une sortie de piste sans place perdue et à moins de
 * MINOR_OFF_TRACK_S n'est pas montrée (revue UX : elle chargeait la carte sans rien dire). Seuls les
 * événements placés sur le circuit restent.
 */
export function mapEvents(doc: SemaineDoc): WeekMapEvents {
  const overtakes = (doc.depassements?.liste ?? []).filter(
    (o) => !(o.gagne && (o.tags ?? []).includes('erreur_adverse') && !o.avoided_incident),
  );
  const mistakes = doc.mistakes?.list ?? [];
  const kept = new Set<string>();
  const placesLost = new Map<string, number>();
  // La règle se juge course par course : une erreur n'explique que les dépassements de sa course.
  for (const race of new Set([...overtakes.map((o) => o.course), ...mistakes.map((m) => m.race)])) {
    const moments: AbsorbableMoment[] = [
      ...overtakes
        .filter((o) => o.course === race)
        .map((o) => ({
          id: o.id,
          type: o.gagne ? 'depassement_gagne' : 'depassement_perdu',
          peak_s: o.t_s ?? null,
          position_before: o.position_avant ?? null,
          position_after: o.position_apres ?? null,
        })),
      ...mistakes.filter((m) => m.race === race),
    ];
    const out = absorbIntoMistakes(moments);
    out.moments.forEach((m) => kept.add(m.id));
    out.placesLost.forEach((n, id) => placesLost.set(id, n));
  }
  return {
    overtakes: overtakes.flatMap((o) => (o.carte && kept.has(o.id) ? [{ ...o, carte: o.carte }] : [])),
    mistakes: mistakes.flatMap((m) => {
      const lost = placesLost.get(m.id) ?? 0;
      const minor = m.type === 'sortie_piste' && lost === 0 && (m.time_lost_s ?? 0) < MINOR_OFF_TRACK_S;
      return m.map && !minor ? [{ mistake: { ...m, map: m.map }, placesLost: lost }] : [];
    }),
  };
}

/** Ce que dit une erreur de la carte (« Sortie de piste, +5,9 s, je perds 4 places, tour 5 »). */
export function mistakeTitle(mistake: WeekMistake, placesLost: number): string {
  return withLap(mistakeLabel(mistake, placesLost, false, mistake.time_lost_s), mistake.lap);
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

/** Ce que dit un moment du montage, comme le dirait le pilote (« Bataille avec Paul Stirrat, tour 6 »). */
export function momentTitle(moment: Pick<WeekMoment, 'type' | 'adversaire' | 'tags' | 'tour'>): string {
  return withLap(
    momentLabel({ type: moment.type, opponent: moment.adversaire ?? null, position_before: null, position_after: null, tags: moment.tags ?? [] }),
    moment.tour,
  );
}

/**
 * Ce que dit un dépassement de la carte (« Je dépasse David Pagan, P6 à P5, tour 1 ») ; une esquive le dit
 * avec le libellé de Une course (« J'évite l'incident de Søren Holm, P4 à P3, tour 2 »).
 */
export function overtakeTitle(
  o: Pick<WeekOvertake, 'gagne' | 'adversaire' | 'position_avant' | 'position_apres' | 'tour' | 'avoided_incident'>,
): string {
  // « P6 à P6 » ne dit rien : les places ne sont écrites que si elles changent.
  const moved = o.position_avant !== o.position_apres;
  const before = moved ? (o.position_avant ?? null) : null;
  const after = moved ? (o.position_apres ?? null) : null;
  if (o.gagne && o.avoided_incident) {
    const where = before != null && after != null ? `, ${formatPosition(before)} à ${formatPosition(after)}` : '';
    const label = momentLabel({ type: 'incident_evite', opponent: o.adversaire ?? null, position_before: null, position_after: null, tags: [] });
    return withLap(`${label}${where}`, o.tour);
  }
  return withLap(
    momentLabel({
      type: o.gagne ? 'depassement_gagne' : 'depassement_perdu',
      opponent: o.adversaire ?? null,
      position_before: before,
      position_after: after,
      tags: [],
    }),
    o.tour,
  );
}
