// Page « Une course », haut de page validé avec Quentin le 20/12 (spec de l'appli, section Une course) :
// la vidéo (Résumé par défaut, Course entière), la position sur le circuit, ma position tour par
// tour et la frise « Mes moments ». Tout se cale sur l'instant montré par la vidéo.
// Bas de page validé le 20/12 : « Mes tours sur cette course » (le tableau, puis côte à côte la
// régularité et mes virages face aux pilotes de mon niveau) et « Face aux autres pilotes de la
// course » (mon chrono face au vainqueur, tour par tour, avec le contexte de chaque tour).
import { useEffect, useMemo, useState } from 'react';
import {
  Button,
  Card,
  Chart,
  Columns,
  Grid,
  DataTable,
  EmptyState,
  LapSpread,
  LapTimeText,
  Legend,
  MomentsTimeline,
  PageHeader,
  PlacesText,
  Section,
  Stat,
  StatRow,
  Select,
  Stack,
  TrackMap,
  VideoMenu,
  VideoOverlay,
  VideoPlayer,
  Weather,
  type Column,
  type LegendItem,
  type TimelineItem,
  type VideoSeek,
} from '@/components';
import type { IndexDoc, RaceViewDoc } from '@/formats/generated';
import { mediaUrl, useRace, useRaces } from '@/lib/api';
import {
  formatDateTime,
  formatGap,
  formatLapTime,
  formatNumber,
  formatPosition,
  formatSeconds,
  formatSectorTime,
  gapTone,
} from '@/lib/format';
import { cornerHeading, cornerName, cornerNumber } from '@/lib/corners';
import { cornerTone, exclusionReason, SAME_GAP_S, STEADY_BAND_S, steadyLaps, winnerComparison, worstCorner } from '@/lib/raceLaps';
import {
  carProgressAt,
  groupLabel,
  lapNote,
  lapSpan,
  MISTAKE_LEGEND_LABEL,
  PASSED_LEGEND_LABEL,
  placesLost,
  standaloneMoments,
  mistakeLabel,
  steadyPositions,
  mergeSpans,
  momentKind,
  momentLabel,
  otherLabel,
  raceStateAt,
  type MomentKind,
  type RaceLap,
  type RaceMoment,
  type VideoSegment,
} from '@/lib/race';

type VideoMode = 'summary' | 'full';

const WEATHER_INFO =
  'Températures : moyenne pendant la course (pour l’air, à défaut la valeur annoncée). Vent : celui qu’iRacing annonce pour la course ; les flèches sur la carte montrent où il va.';

const VIDEO_MODES = [
  { id: 'summary', label: 'Résumé' },
  { id: 'full', label: 'Course entière' },
] as const;

const KIND_LEGEND: Record<MomentKind, LegendItem> = {
  overtake: { label: 'je dépasse', marker: 'up', tone: 'gain' },
  passed: { label: PASSED_LEGEND_LABEL, marker: 'up', tone: 'muted' },
  overtaken: { label: 'je suis dépassé', marker: 'down', tone: 'loss' },
  mistake: { label: MISTAKE_LEGEND_LABEL, marker: 'diamond', tone: 'incident' },
  start: { label: 'départ, arrivée', marker: 'square', tone: 'neutral' },
  finish: { label: 'départ, arrivée', marker: 'square', tone: 'neutral' },
  battle: { label: 'bataille', marker: 'bar', tone: 'neutral' },
  other: { label: 'autre moment', marker: 'diamond', tone: 'muted' },
};

const MAP_LEGEND: readonly LegendItem[] = [
  { label: 'moi', marker: 'circle', tone: 'me' },
  { label: 'autres voitures', marker: 'dot', tone: 'muted' },
  { label: 'ligne d’arrivée', marker: 'line', tone: 'neutral' },
];

const LAPS_LEGEND: readonly LegendItem[] = [
  { label: 'meilleur tour', marker: 'square', tone: 'best-lap' },
  { label: 'meilleur secteur', marker: 'square', tone: 'best-sector' },
];

const STEADY_LEGEND: readonly LegendItem[] = [
  { label: 'tour propre', marker: 'circle', tone: 'neutral' },
  { label: 'tour pas propre', marker: 'circle', tone: 'loss' },
  { label: 'meilleur tour', marker: 'circle', tone: 'best-lap' },
  { label: 'tour théorique', marker: 'diamond', tone: 'best-sector' },
  { label: 'moyenne des tours propres', marker: 'dashed-line', tone: 'muted' },
  { label: `à moins de ${formatSeconds(STEADY_BAND_S, 1)} de ma moyenne`, marker: 'square', tone: 'band' },
];

const CORNERS_LEGEND: readonly LegendItem[] = [
  { label: 'plus rapide', marker: 'circle', tone: 'gain' },
  { label: 'pareil', marker: 'circle', tone: 'muted' },
  { label: 'plus lent', marker: 'circle', tone: 'loss' },
  { label: 'ligne d’arrivée', marker: 'line', tone: 'neutral' },
];

// Chaque entrée dit quand elle sert : seules les marques présentes sur le graphique sont légendées.
const WINNER_LEGEND: readonly (LegendItem & { shown: (c: ReturnType<typeof winnerComparison>) => boolean })[] = [
  { label: 'au-dessus : je mets la pression', marker: 'band-above', tone: 'neutral', shown: (c) => [c.me, c.winner].some((s) => s?.bands.some((b) => b.above)) },
  { label: 'au-dessous : je suis sous pression', marker: 'band-below', tone: 'neutral', shown: (c) => [c.me, c.winner].some((s) => s?.bands.some((b) => b.below)) },
  { label: 'vainqueur : mêmes traits, en ambre', marker: 'band-above', tone: 'winner', shown: (c) => (c.winner?.bands.length ?? 0) > 0 },
  { label: 'attaque ou défense probable', marker: 'hollow-square', tone: 'neutral', shown: (c) => c.marks.some((m) => m.shape === 'square') },
  { label: 'je dépasse', marker: 'up', tone: 'gain', shown: (c) => c.marks.some((m) => m.shape === 'up' && m.tone === 'gain') },
  { label: PASSED_LEGEND_LABEL, marker: 'up', tone: 'muted', shown: (c) => c.marks.some((m) => m.shape === 'up' && m.tone === 'muted') },
  { label: 'je suis dépassé', marker: 'down', tone: 'loss', shown: (c) => c.marks.some((m) => m.shape === 'down') },
  { label: MISTAKE_LEGEND_LABEL, marker: 'diamond', tone: 'incident', shown: (c) => c.marks.some((m) => m.shape === 'diamond') },
];

export interface RacePageProps {
  /** Course demandée par l'adresse ; `null` : la plus récente. */
  raceId: string | null;
  onOpenRace: (id: string) => void;
  /** Retour à la liste « Mes courses ». */
  onBack: () => void;
  /** Appelé quand une course est bien chargée (le menu « Une course » y revient). */
  onShown?: (id: string) => void;
}

export function RacePage({ raceId, onOpenRace, onBack, onShown }: RacePageProps) {
  const races = useRaces();
  const latest = races.status === 'ready' ? (races.data.courses[0]?.id ?? null) : null;
  const id = raceId ?? latest;
  const race = useRace(id);
  const shownId = race.status === 'ready' ? race.data.id : null;
  useEffect(() => {
    if (shownId !== null) onShown?.(shownId);
  }, [shownId, onShown]);

  if (races.status === 'error' || race.status === 'error') {
    const kind = races.status === 'error' ? races.kind : race.status === 'error' ? race.kind : 'unreadable';
    return (
      <>
        <PageHeader title="Une course" />
        {kind === 'offline' ? (
          <EmptyState title="L’appli ne trouve pas ses données.">
            Le serveur des données ne répond pas : le lancer avec python -m iretro.server.
          </EmptyState>
        ) : kind === 'missing' ? (
          <EmptyState title="Cette course n’est pas encore analysée.">
            {latest !== null && latest !== id && (
              <Button onClick={() => onOpenRace(latest)}>Voir ma dernière course</Button>
            )}
          </EmptyState>
        ) : (
          <EmptyState title="Les données de cette course ne se lisent pas." />
        )}
      </>
    );
  }
  if (races.status === 'ready' && races.data.courses.length === 0) {
    return (
      <>
        <PageHeader title="Une course" />
        <EmptyState title="Aucune course analysée pour l’instant." />
      </>
    );
  }
  if (race.status !== 'ready' || races.status !== 'ready') {
    return (
      <>
        <PageHeader title="Une course" />
        <EmptyState title="Chargement de la course…" />
      </>
    );
  }
  // Une clé par course : changer de course repart d'un état neuf (vidéo, moment choisi).
  return <RaceView key={race.data.id} race={race.data} races={races.data} onOpenRace={onOpenRace} onBack={onBack} />;
}

function segmentsOf(race: RaceViewDoc, mode: VideoMode): VideoSegment[] {
  if (mode === 'summary') {
    return race.videos.summary.map((clip) => ({
      src: mediaUrl(clip.path),
      videoStart: clip.video_start_s,
      from: clip.start_s,
      to: clip.end_s,
    }));
  }
  return race.videos.full.map((part) => ({
    src: mediaUrl(part.path),
    videoStart: part.video_start_s,
    from: part.video_start_s,
    to: part.video_end_s ?? race.race.end_s ?? part.video_start_s + 3600,
  }));
}

/** Le moment en cours à l'instant t : une action plutôt qu'une bataille, qui dure plus longtemps. */
function momentAt(moments: readonly RaceMoment[], t: number): RaceMoment | null {
  const current = moments.filter((m) => m.start_s != null && m.end_s != null && t >= m.start_s && t <= m.end_s);
  return current.find((m) => momentKind(m) !== 'battle') ?? current[0] ?? null;
}

function RaceView({
  race,
  races,
  onOpenRace,
  onBack,
}: {
  race: RaceViewDoc;
  races: IndexDoc;
  onOpenRace: (id: string) => void;
  onBack: () => void;
}) {
  const summary = useMemo(() => segmentsOf(race, 'summary'), [race]);
  const full = useMemo(() => segmentsOf(race, 'full'), [race]);
  const [mode, setMode] = useState<VideoMode>(summary.length > 0 || full.length === 0 ? 'summary' : 'full');
  const segments = mode === 'summary' ? summary : full;
  const raceStart = race.race.start_s ?? 0;
  const [now, setNow] = useState<number>(segments[0]?.from ?? raceStart);
  const [seek, setSeek] = useState<VideoSeek | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  // Tant que rien n'a été lancé, pas de repère de l'instant de la vidéo sur la frise ni le graphique.
  const [engaged, setEngaged] = useState(false);

  const laps = race.laps;
  const lapsTotal = race.laps_total ?? laps.length;
  const bestLap = laps.find((lap) => lap.best);
  const state = raceStateAt(race.timeline, now);
  const shownMoments = useMemo(() => standaloneMoments(race.moments), [race.moments]);
  const current = momentAt(shownMoments, now);

  const items: TimelineItem[] = useMemo(() => {
    // Les pilotes qui me passent pendant mon erreur en sont la conséquence : comptés dans l'erreur.
    const all = shownMoments
      .filter((m) => m.start_s != null && m.end_s != null)
      .map((m) => {
        const start = m.start_s ?? 0;
        const end = m.end_s ?? start;
        const kind = momentKind(m);
        const span = lapSpan(start, kind === 'battle' ? end : start, laps);
        return {
          id: m.id,
          kind,
          type: m.kind,
          at: m.peak_s ?? start,
          start,
          end,
          label: (() => {
            const text = kind === 'mistake' ? mistakeLabel(m, placesLost(m)) : momentLabel(m);
            return span ? `${text}, ${span}` : text;
          })(),
          ...(m.opponent ? { opponent: m.opponent } : {}),
        };
      });
    // Les batailles proches contre un même pilote n'en font qu'une, comme dans la maquette.
    const battles = mergeSpans(
      all.filter((i) => i.kind === 'battle'),
      (i) => i.opponent ?? '',
    ).map(({ first, start, end }) => {
      const span = lapSpan(start, end, laps);
      const label = `Bataille avec ${first.opponent ?? 'un pilote'}`;
      return { ...first, start, end, label: span ? `${label}, ${span}` : label };
    });
    return [...all.filter((i) => i.kind !== 'battle'), ...battles];
  }, [shownMoments, laps]);
  const legend = useMemo(() => {
    const seen = new Map<string, LegendItem>();
    const others = new Set<string>();
    for (const item of items) {
      if (item.kind === 'other') others.add(otherLabel(item.type ?? ''));
      else seen.set(KIND_LEGEND[item.kind].label, KIND_LEGEND[item.kind]);
    }
    const order = ['je dépasse', PASSED_LEGEND_LABEL, 'je suis dépassé', KIND_LEGEND.mistake.label, 'départ, arrivée', 'bataille'];
    const main = [...seen.values()].sort((a, b) => order.indexOf(a.label) - order.indexOf(b.label));
    // Les moments rares (incident évité, sortie des stands) disent ce qu'ils sont.
    return others.size > 0 ? [...main, { ...KIND_LEGEND.other, label: [...others].join(', ') }] : main;
  }, [items]);
  const range: [number, number] = useMemo(() => {
    const first = Math.min(raceStart, ...items.map((i) => i.start));
    return [first - 5, race.race.end_s ?? raceStart + 60];
  }, [items, raceStart, race.race.end_s]);
  const ticks = useMemo(
    () => [
      ...laps.filter((l) => l.start_s != null).map((l) => ({ at: l.start_s ?? 0, label: l.n === 1 ? 'Départ' : `Tour ${l.n}` })),
      ...(race.race.checkered_s != null ? [{ at: race.race.checkered_s, label: 'Arrivée' }] : []),
    ],
    [laps, race.race.checkered_s],
  );

  const onSelect = (item: TimelineItem) => {
    setSelected(item.id);
    setEngaged(true);
    // On démarre une seconde avant le moment, pour le voir arriver. Un moment que le résumé ne
    // montre pas (la frise les montre tous) se voit dans la course entière, comme un clic dans le vide.
    const t = item.start - 1;
    if (mode === 'summary' && !summary.some((s) => item.at >= s.from && item.at < s.to) && full.length > 0) setMode('full');
    setNow(t);
    setSeek((previous) => ({ t, key: (previous?.key ?? 0) + 1 }));
  };

  // Clic dans le vide de la frise : la vidéo va à cet instant. Si le résumé n'a pas de clip à cet
  // instant, on passe à la course entière (accepté par Quentin le 20/12).
  const onPickTime = (t: number) => {
    setSelected(null);
    setEngaged(true);
    if (mode === 'summary' && !summary.some((s) => t >= s.from && t < s.to) && full.length > 0) setMode('full');
    setNow(t);
    setSeek((previous) => ({ t, key: (previous?.key ?? 0) + 1 }));
  };

  const name = (car: number | null) => (car === null ? null : (race.drivers[String(car)] ?? null));
  // Comme à la télé : la voiture devant, moi, la voiture derrière, chacune avec son écart au chrono.
  const myPos = state?.position ?? null;
  const tower = {
    ahead:
      myPos !== null && myPos > 1 && state?.ahead != null
        ? { position: formatPosition(myPos - 1), name: name(state.ahead) ?? '?', gap: state.gapAhead != null ? formatSeconds(state.gapAhead) : '' }
        : null,
    me: myPos !== null ? { position: formatPosition(myPos), name: 'Moi' } : null,
    behind:
      myPos !== null && state?.behind != null
        ? { position: formatPosition(myPos + 1), name: name(state.behind) ?? '?', gap: state.gapBehind != null ? formatSeconds(state.gapBehind) : '' }
        : null,
  };

  const cars = Object.keys(race.timeline.cars).flatMap((car) => {
    const progress = carProgressAt(race.timeline, car, now);
    if (progress === null) return [];
    const isMe = car === String(race.me);
    return [{ id: car, progress, me: isMe, name: isMe ? 'Moi' : (race.drivers[car] ?? `Voiture ${car}`) }];
  });

  // Ma place à chaque seconde, sur l'axe de la frise : elle change au moment même du dépassement.
  const positionTrack = useMemo(
    () => ({
      start: race.timeline.start_s ?? raceStart,
      step: race.timeline.step_s,
      values: steadyPositions(race.timeline.position),
      total: race.starters ?? Math.max(0, ...race.timeline.position.map((p) => p ?? 0)),
    }),
    [race.timeline, race.starters, raceStart],
  );
  const lapAt = (t: number) => {
    const lap = laps.find((l) => l.start_s != null && l.end_s != null && t >= l.start_s && t < l.end_s);
    return lap ? `tour ${lap.n}` : t < raceStart ? 'avant le départ' : 'après l’arrivée';
  };
  const currentLap = state?.lap != null && now >= raceStart ? Math.min(state.lap, laps.at(-1)?.n ?? state.lap) : null;
  const groupName = (group: readonly TimelineItem[]) => {
    const first = group[0];
    if (!first) return '';
    const span = lapSpan(first.start, group.at(-1)?.start ?? first.start, laps);
    return span ? `${groupLabel(first.kind, group.length)}, ${span}` : groupLabel(first.kind, group.length);
  };

  const sectorCount = Math.max(0, ...laps.map((l) => l.sectors_s.length));
  const lapColumns: Column<RaceLap>[] = [
    { id: 'n', header: 'Tour', numeric: true, cell: (lap) => formatNumber(lap.n) },
    {
      id: 'time',
      header: 'Temps',
      numeric: true,
      cell: (lap) => <LapTimeText value={formatLapTime(lap.time_s)} highlight={lap.best ? 'best-lap' : undefined} />,
    },
    ...Array.from({ length: sectorCount }, (_, k): Column<RaceLap> => ({
      id: `s${k + 1}`,
      header: `S${k + 1}`,
      numeric: true,
      cell: (lap) => (
        <LapTimeText value={formatSectorTime(lap.sectors_s[k])} highlight={lap.best_sectors[k] ? 'best-sector' : undefined} />
      ),
    })),
    {
      id: 'places',
      header: 'Places',
      info: 'Places gagnées ou perdues pendant le tour (au premier tour : par rapport à la grille de départ).',
      numeric: true,
      cell: (lap) => <PlacesText places={lap.places} />,
    },
    { id: 'note', header: 'Note', wrap: true, cell: (lap) => lapNote(lap, race.moments) },
  ];

  // Bas de page : régularité sur mes tours, virages face aux pilotes de mon niveau, vainqueur.
  // Régularité : tous mes tours chronométrés hors départ et stand ; les tours propres font la moyenne.
  const spreadLaps = laps.filter((lap): lap is typeof lap & { time_s: number } => lap.n > 1 && !lap.pit && lap.time_s != null);
  const steady = steadyLaps(laps);
  const steadyTimes = steady.map((lap) => lap.time_s);
  const steadyBest = steadyTimes.length > 0 ? Math.min(...steadyTimes) : null;
  const steadyWorst = steadyTimes.length > 0 ? Math.max(...steadyTimes) : null;
  const steadyMean = steadyTimes.length > 0 ? steadyTimes.reduce((a, v) => a + v, 0) / steadyTimes.length : null;
  const bestSectors = Array.from({ length: sectorCount }, (_, k) =>
    laps.find((lap) => lap.best_sectors[k])?.sectors_s[k] ?? null,
  );
  // Tour théorique : mes meilleurs secteurs réunis (les cases bleues du tableau).
  const knownSectors = bestSectors.filter((v): v is number => v != null);
  const theoretical = knownSectors.length > 0 && knownSectors.length === bestSectors.length ? knownSectors.reduce((a, v) => a + v, 0) : null;
  const steadyInfo =
    'Chaque point est un tour, placé selon son temps (sans le départ ni un arrêt au stand). En rouge : pas propre selon iRacing (sortie de piste ou incident, même à 0x) ; le détail au survol. La moyenne et sa zone ne comptent que les tours propres. Un tour bien plus lent que les autres est écrit sous le graphique, pour garder l’échelle lisible. Le losange : mon tour théorique (mes meilleurs secteurs réunis).';
  const worst = worstCorner(race.corners);
  const levelInfo = `Pilotes de mon niveau : les ${race.level.drivers.length} pilotes de cette course dont le tour moyen est à moins de ${formatSeconds(race.level.max_gap_s, 1)} du mien. Dans chaque virage, mon temps médian comparé au leur, passages propres seulement. Gris : moins de ${formatSeconds(SAME_GAP_S)} d’écart.`;
  const comparison = winnerComparison(race);
  const winnerLegend = WINNER_LEGEND.filter((item) => item.shown(comparison)).map(({ label, marker, tone }) => ({ label, marker, tone }));
  const behindWinner =
    race.field.my_mean_lap_s != null && race.winner?.mean_lap_s != null ? race.field.my_mean_lap_s - race.winner.mean_lap_s : null;
  const behindBest = bestLap?.time_s != null && race.field.best_lap_s != null ? bestLap.time_s - race.field.best_lap_s : null;

  const raceOptions = races.courses.map((c) => ({ id: c.id, label: `${c.circuit ?? c.id}, ${formatDateTime(c.date)}` }));
  // Une pénalité peut changer la place : celle de la ligne (graphique) et le classement se disent toutes deux.
  const penalised = race.finish_on_track != null && race.finish != null && race.finish_on_track !== race.finish;

  return (
    <Stack>
      <PageHeader
        back={{ label: 'Mes courses', onClick: onBack }}
        title={[race.track, race.car].filter(Boolean).join(' · ') || race.id}
        context={formatDateTime(race.date)}
        filters={
          raceOptions.length > 1 ? <Select label="Course" options={raceOptions} value={race.id} onChange={onOpenRace} /> : undefined
        }
      />
      <StatRow>
        <Stat label="Départ" value={formatPosition(race.grid)} />
        {penalised ? (
          <Stat
            label="Arrivée"
            value={formatPosition(race.finish)}
            info={`Place au classement officiel, après pénalité : ${formatPosition(race.finish_on_track)} sur la ligne d’arrivée. La courbe de ma position suit la piste.`}
          />
        ) : (
          <Stat label="Arrivée" value={formatPosition(race.finish)} />
        )}
        <Stat label="Tours" value={formatNumber(lapsTotal)} />
        {bestLap?.time_s != null && <Stat label="Mon meilleur tour" value={formatLapTime(bestLap.time_s)} />}
        {race.starters != null && <Stat label="Partants" value={formatNumber(race.starters)} />}
        {race.sof != null && <Stat label="Niveau du plateau (SOF)" value={formatNumber(race.sof)} />}
        {race.incidents != null && <Stat label="Points d’incident" value={formatNumber(race.incidents)} info="Le compteur d’incidents d’iRacing pour ma voiture (1x, 2x, 4x)." />}
      </StatRow>
      <Columns
        main={
          <>
            {summary.length === 0 && full.length === 0 ? (
              <Card title="Vidéo">
                <EmptyState title="Pas encore de vidéo pour cette course." />
              </Card>
            ) : (
              <VideoPlayer
                label={mode === 'summary' ? 'Résumé de la course' : 'Course entière'}
                segments={segments}
                seek={seek}
                onTime={setNow}
                moments={{ items, selected, onSelect, groupLabel: groupName }}
                onPlayingChange={(playing) => {
                  if (playing) setEngaged(true);
                }}
                empty={mode === 'summary' ? 'Pas de résumé pour cette course.' : 'Pas de vidéo de la course entière.'}
                controls={
                  // Le choix n'apparaît que si les deux vidéos existent.
                  summary.length > 0 && full.length > 0 ? (
                    <VideoMenu label="Vidéo" options={VIDEO_MODES} value={mode} onChange={setMode} />
                  ) : undefined
                }
                overlay={
                  <VideoOverlay
                    ahead={tower.ahead}
                    me={tower.me}
                    behind={tower.behind}
                    lap={currentLap !== null ? { value: `Tour ${currentLap}`, total: formatNumber(lapsTotal) } : null}
                    moment={current ? (momentKind(current) === 'mistake' ? mistakeLabel(current, placesLost(current)) : momentLabel(current)) : null}
                  />
                }
              />
            )}
          </>
        }
        aside={
          <>
            <Card
              title="Position sur le circuit"
              {...(race.weather ? { info: WEATHER_INFO } : {})}
              action={race.map ? <Legend items={MAP_LEGEND} label="Légende de la carte" /> : undefined}
            >
              <Stack>
                {race.weather && <Weather weather={race.weather} />}
                {race.map ? (
                  <TrackMap
                    points={race.map.points}
                    sectors={race.map.sectors}
                    cars={cars}
                    {...(race.weather?.wind_from_deg != null ? { windFromDeg: race.weather.wind_from_deg } : {})}
                    label={`Carte du circuit${state?.position != null ? `, ma voiture en ${formatPosition(state.position)}` : ''}`}
                  />
                ) : (
                  <EmptyState title="Le tracé de ce circuit n’a pas pu être dessiné pour cette course." />
                )}
              </Stack>
            </Card>
          </>
        }
      />
      <Card
        title="Mes moments"
        info={
          summary.length > 0 || full.length > 0
            ? 'Les moments de ma course, et ma place à chaque instant. Un clic lance la vidéo du moment. Un chiffre à côté d’une marque : plusieurs moments du même genre au même endroit. Le trait blanc suit la vidéo.'
            : 'Les moments de ma course, et ma place à chaque instant. Un clic place la carte sur le moment. Un chiffre à côté d’une marque : plusieurs moments du même genre au même endroit.'
        }
        action={<Legend items={legend} label="Légende de la frise" />}
      >
        <MomentsTimeline
          items={items}
          ticks={ticks}
          range={range}
          now={engaged ? now : null}
          selected={selected}
          onSelect={onSelect}
          groupLabel={groupName}
          positions={positionTrack}
          describeTime={lapAt}
          onPickTime={onPickTime}
        />
      </Card>
      <Section title="Mes tours sur cette course">
        <Card
          title={`Mes ${formatNumber(laps.length)} tours`}
          level={3}
          info="Violet : mon meilleur tour. Bleu : mon meilleur temps dans chaque secteur. Ne comptent que les tours propres (sans départ, arrêt au stand, sortie de piste ni incident selon iRacing)."
          action={<Legend items={LAPS_LEGEND} label="Légende du tableau" />}>
          <DataTable
            caption="Mes tours : chrono, secteurs, places gagnées ou perdues"
            columns={lapColumns}
            rows={laps}
            rowKey={(lap) => String(lap.n)}
          />
        </Card>
        <Grid columns={2} align="start">
          <Card
            title={`Régularité : mes ${formatNumber(spreadLaps.length)} tours, dont ${formatNumber(steady.length)} propres`}
            level={3}
            info={steadyInfo}
          >
            {spreadLaps.length > 0 ? (
              <Stack>
                <Legend
                  items={[
                    steady.length > 0 ? STEADY_LEGEND[0] : undefined,
                    spreadLaps.length > steady.length ? STEADY_LEGEND[1] : undefined,
                    // Violet = mon meilleur tour de la course, comme dans le tableau.
                    spreadLaps.some((lap) => lap.best) ? STEADY_LEGEND[2] : undefined,
                    ...(theoretical != null ? [STEADY_LEGEND[3]] : []),
                    steadyMean != null ? { ...STEADY_LEGEND[4], label: `moyenne des tours propres ${formatLapTime(steadyMean)}` } : undefined,
                    steadyMean != null ? STEADY_LEGEND[5] : undefined,
                  ].filter((item): item is LegendItem => item !== undefined)}
                  label="Légende de la régularité"
                />
                <LapSpread
                  laps={spreadLaps.map((lap) => {
                    const why = exclusionReason(lap, race.moments);
                    return { n: lap.n, time: lap.time_s, best: lap.best, clean: lap.clean, ...(why ? { note: why } : {}) };
                  })}
                  theoretical={theoretical}
                  band={STEADY_BAND_S}
                  format={(v, digits) => formatLapTime(v, digits)}
                  axisLabel="Temps au tour (min:s)"
                  label={`Mes ${spreadLaps.length} tours, dont ${steady.length} propres${
                    steadyBest != null ? `, de ${formatLapTime(steadyBest)} à ${formatLapTime(steadyWorst)}` : ''
                  }`}
                />
              </Stack>
            ) : (
              <EmptyState title="Aucun tour chronométré sur cette course." />
            )}
          </Card>
          <Card title="Mes virages face aux pilotes de mon niveau" level={3} info={levelInfo}>
            {race.map && race.corners.some((c) => c.gap_s != null) ? (
              <Stack>
                <Legend items={CORNERS_LEGEND} label="Légende de la carte des virages" />
                {worst && (
                  <Stat label={`Pire virage : ${worst.name === worst.id ? cornerNumber(worst.id) : worst.name}`} value={formatGap(worst.gap_s)} tone={gapTone(worst.gap_s)} detail="par tour" />
                )}
                <TrackMap
                  points={race.map.points}
                  corners={race.corners.flatMap((c) =>
                    c.apex_pct == null || c.gap_s == null
                      ? []
                      : [
                          {
                            id: c.id,
                            progress: c.apex_pct,
                            value: formatGap(c.gap_s),
                            tone: cornerTone(c.gap_s),
                            description: `${cornerHeading(c.id, c.name)} : ${formatGap(c.gap_s)} par tour face aux pilotes de mon niveau`,
                          },
                        ],
                  )}
                  label={`Carte des virages, écart par tour face aux pilotes de mon niveau : ${race.corners
                    .map((c) => `${cornerName(c.id, c.name)} ${formatGap(c.gap_s)}`)
                    .join(', ')}`}
                />
              </Stack>
            ) : (
              <EmptyState
                title={
                  race.level.drivers.length === 0
                    ? 'Aucun pilote de mon niveau dans cette course.'
                    : 'Les virages de cette course ne sont pas encore analysés.'
                }
              />
            )}
          </Card>
        </Grid>
      </Section>
      <Section title="Face aux autres pilotes de la course">
        <Card
          title="Mon chrono face au vainqueur, tour par tour"
          level={3}
          info="Le départ n’est pas montré. Trait au-dessus d’un point : une voiture devant à moins de 1 s pendant au moins la moitié du tour (je mets la pression). Trait au-dessous : une voiture derrière à moins de 1 s (je suis sous pression). Les deux : dans un train. Aucun trait : ni pression mise ni subie. Attaque ou défense probable : du temps perdu dans un virage avec une voiture à moins de 0,5 s (à confirmer par la télémétrie), chiffré par rapport à mon temps médian dans ce virage. Une erreur est chiffrée par rapport à ma moyenne des tours propres. Le vainqueur a les mêmes traits, en ambre."
          action={<Legend items={winnerLegend} label="Légende du graphique" />}
        >
          {race.winner ? (
            <Stack>
              <StatRow>
                <Stat
                  label="Mon tour moyen face au vainqueur"
                  info="Mon tour moyen comparé au tour moyen du vainqueur, sur nos tours chronométrés sans départ, arrêt au stand ni sortie de piste."
                  value={formatGap(behindWinner)}
                  tone={gapTone(behindWinner)}
                  detail="par tour"
                />
                <Stat
                  label="Mon meilleur tour face au meilleur de la course"
                  info="Mon meilleur tour comparé au meilleur tour de la course, pilotes de ma classe, tours propres."
                  value={formatGap(behindBest)}
                  tone={gapTone(behindBest)}
                  detail={
                    race.field.my_best_rank != null
                      ? `${race.field.my_best_rank === 1 ? '1er' : `${race.field.my_best_rank}e`} meilleur tour sur ${race.field.cars}`
                      : undefined
                  }
                />
              </StatRow>
              <Chart
                title="Mon chrono face au vainqueur, tour par tour"
                hideTitle
                x={{ kind: 'number', label: 'Tour' }}
                y={{ label: 'Temps au tour', unit: 'min:s', format: (v) => formatLapTime(v, 1), formatValue: (v) => formatLapTime(v) }}
                series={[
                  { id: 'me', name: 'Moi', tone: 'main', points: comparison.me.points, bands: comparison.me.bands },
                  ...(comparison.winner
                    ? [
                        {
                          id: 'winner',
                          name: `Vainqueur (${race.winner.name ?? 'pilote inconnu'})`,
                          tone: 'reference' as const,
                          points: comparison.winner.points,
                          bands: comparison.winner.bands,
                        },
                      ]
                    : []),
                ]}
                marks={comparison.marks}
                height={280}
              />
            </Stack>
          ) : (
            <EmptyState
              title={
                race.field.won
                  ? 'J’ai gagné cette course : pas de vainqueur à qui me comparer.'
                  : 'Classement à l’arrivée inconnu : pas de vainqueur à qui me comparer.'
              }
            />
          )}
        </Card>
      </Section>
    </Stack>
  );
}
