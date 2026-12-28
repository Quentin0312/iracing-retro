// Page « La semaine », validée avec Quentin sur la maquette (spec de l'appli, section La semaine) : le
// condensé d'une semaine de course (même circuit, même voiture). En haut la semaine en chiffres ; la carte
// du circuit avec mes virages (zones, écart face aux pilotes de mon niveau) et mes moments, au mètre près,
// sur toute la piste ; mes passages dans le virage choisi ; mes chronos course après course.
// Quand je reviens sur un circuit, un bouton y réunit toutes mes semaines (`visits`) : la même page, où la carte
// montre les virages qui ont nettement changé depuis la fois d'avant et mes plus beaux dépassements.
// Un clic sur un moment ou un passage ouvre sa vidéo par-dessus la page, quelques secondes avant.
import { useMemo, useState } from 'react';
import {
  Button,
  Card,
  CornerPlace,
  Chart,
  EmptyState,
  Fact,
  Facts,
  FilterMenu,
  OfflineState,
  Grid,
  Legend,
  MomentShape,
  PageHeader,
  PassageList,
  PlaceGapChart,
  Stack,
  TrackMap,
  VideoDialog,
  type PlayerLayer,
  type LegendItem,
  type PassageRow,
  type TrackMapCorner,
  type TrackMapMark,
} from '@/components';
import { atCorner, cornerHeading } from '@/lib/corners';
import { mediaUrl, useVideoLead, useWeek, useWeeks, type WeekView } from '@/lib/api';
import {
  formatDateTime,
  formatDuration,
  formatGap,
  formatLapTime,
  formatNumber,
  gapTone,
  trackLabel,
} from '@/lib/format';
import { seasonWeekDate } from '@/lib/seasonWeek';
import type { VideoSegment } from '@/lib/player/playlist';
import { MISTAKE_LEGEND_LABEL, momentKind } from '@/lib/race';
import { categoryName } from '@/lib/races';
import { isRemote } from '@/lib/remote';
import {
  bestLapOfWeek,
  bestOvertakes,
  cornerChange,
  cornerChangeText,
  cornerTone,
  momentSegment,
  momentTitle,
  overtakeMark,
  overtakeTitle,
  passageLabel,
  passagesOf,
  pickVideo,
  mapEvents,
  mistakeTitle,
  racesInOrder,
  summarySegments,
  visitGroups,
  visitsMapTitle,
  volumeOf,
  weekChoices,
  weekLabel,
  weatherRows,
  type WeekCorner,
  type WeekItem,
  type WeekVideo,
} from '@/lib/week';

/** Les mots de la page, pour une semaine et pour toutes mes semaines sur le circuit. */
const WEEK_WORDS = {
  facts: 'Ma semaine',
  bestLap: 'Mon meilleur tour de la semaine',
  summary: 'Résumé de la semaine',
  mapInfo:
    'Zones : mon écart par passage dans chaque virage face aux pilotes de mon niveau (tours propres). Repères : mes dépassements, ceux que je subis et mes erreurs, là où ils ont eu lieu ; un pilote qui me passe pendant mon erreur compte dans l’erreur. Cachés : les sorties de piste sans perte, les voitures en difficulté que je double, sauf si j’évite leur incident. Un clic sur un repère ouvre la vidéo, sur un virage mes passages.',
  mapLabel: 'Carte du circuit : mes virages face aux pilotes de mon niveau, mes dépassements et mes erreurs de la semaine',
  playerMapLabel: 'Carte de la semaine : le moment ouvert et les autres',
  overtakes: 'je dépasse',
  passagesInfo: 'Mon temps dans ce virage à chaque passage de la semaine, comparé à mon meilleur passage. Barre pleine : 1 s ou plus. Le bouton ouvre la vidéo du passage.',
  action: 'Moment de la semaine',
};
const VISITS_WORDS: typeof WEEK_WORDS = {
  facts: 'Mes semaines ici',
  bestLap: 'Mon meilleur tour ici',
  summary: 'Mes plus belles actions',
  mapInfo:
    'Virages : mon passage habituel (la médiane de mes passages propres, sans pluie) dans ma dernière semaine ici, face à celui de la semaine d’avant. Sans chiffre : le hasard suffit à expliquer l’écart. Repères : ceux de mes plus belles actions qui sont des dépassements. Un clic sur un repère ouvre la vidéo, sur un virage mes passages.',
  mapLabel: 'Carte du circuit : ce que chaque virage a changé depuis la semaine d’avant, et mes plus beaux dépassements',
  playerMapLabel: 'Carte du circuit : le dépassement ouvert et les autres',
  overtakes: 'mes plus beaux dépassements',
  passagesInfo: 'Mon temps dans ce virage à chaque passage de toutes mes semaines ici, comparé à mon meilleur passage. Barre pleine : 1 s ou plus. Le bouton ouvre la vidéo du passage.',
  action: 'Ma plus belle action',
};

const CORNER_LEGEND: LegendItem = { label: 'écart à mon niveau', marker: 'corner', tone: 'muted' };
const MARK_LEGEND: readonly (LegendItem & Pick<TrackMapMark, 'tone'>)[] = [
  { label: 'je suis dépassé', marker: 'down', tone: 'loss' },
  { label: MISTAKE_LEGEND_LABEL, marker: 'diamond', tone: 'incident' },
  { label: 'incident évité', marker: 'diamond', tone: 'muted' },
];

/** Une vidéo à ouvrir par-dessus la page. */
interface Playing {
  title: string;
  subtitle?: string;
  segments: VideoSegment[];
  /** D'où elle vient, montré à droite dans le lecteur pour passer à une autre sans fermer ; `id` : l'élément cliqué. */
  from?: { side: 'map' | 'passages'; id: string };
}

export interface WeekPageProps {
  /** Semaine demandée par l'adresse ; `null` : la plus récente. */
  weekKey: string | null;
  onOpenWeek: (key: string) => void;
}

export function WeekPage({ weekKey, onOpenWeek }: WeekPageProps) {
  const weeks = useWeeks();
  // La semaine d'où j'ai réuni toutes celles du circuit : le bouton, éteint, y ramène.
  const [leftFrom, setLeftFrom] = useState<string | null>(null);
  const latest = weeks.status === 'ready' ? (weeks.data.weeks[0]?.key ?? null) : null;
  // La semaine ouverte d'office le reste : une semaine plus récente qui arrive s'ajoute au choix, sans changer la page.
  const [opened, setOpened] = useState<string | null>(null);
  if (opened === null && latest !== null) setOpened(latest);
  const key = weekKey ?? opened;
  const week = useWeek(key);

  if (weeks.status === 'error' || week.status === 'error') {
    const kind = weeks.status === 'error' ? weeks.kind : week.status === 'error' ? week.kind : 'unreadable';
    return (
      <>
        <PageHeader title="La semaine" />
        {kind === 'offline' ? (
          <OfflineState />
        ) : kind === 'missing' ? (
          <EmptyState title="Cette semaine n’est pas encore analysée.">
            {latest !== null && latest !== key && <Button onClick={() => onOpenWeek(latest)}>Voir ma dernière semaine</Button>}
          </EmptyState>
        ) : (
          <EmptyState title="Les données de cette semaine ne se lisent pas." />
        )}
      </>
    );
  }
  if (weeks.status === 'ready' && weeks.data.weeks.length === 0) {
    return (
      <>
        <PageHeader title="La semaine" />
        <EmptyState title="Aucune course analysée pour l’instant." />
      </>
    );
  }
  if (week.status !== 'ready' || weeks.status !== 'ready') {
    return (
      <>
        <PageHeader title="La semaine" />
        <EmptyState title="Chargement de la semaine…" />
      </>
    );
  }
  // Une clé par semaine : changer de semaine repart d'un état neuf (virage choisi, vidéo ouverte).
  const { key: shown } = week.data;
  const openVisits = (combo: string) => {
    setLeftFrom(shown);
    onOpenWeek(combo);
  };
  const closeVisits = () => {
    const here = weeks.data.weeks.filter((w) => w.combo === shown);
    const back = here.find((w) => w.key === leftFrom) ?? here[0];
    if (back) onOpenWeek(back.key);
  };
  return <WeekContent key={shown} view={week.data} weeks={weeks.data.weeks} onOpenWeek={onOpenWeek} onOpenVisits={openVisits} onCloseVisits={closeVisits} />;
}

function WeekContent({
  view,
  weeks,
  onOpenWeek,
  onOpenVisits,
  onCloseVisits,
}: {
  view: WeekView;
  weeks: WeekItem[];
  onOpenWeek: (key: string) => void;
  /** Réunit toutes mes semaines sur ce circuit avec cette voiture (`combo` de la liste). */
  onOpenVisits: (combo: string) => void;
  /** Revient à la semaine d'où je les ai réunies. */
  onCloseVisits: () => void;
}) {
  const doc = view.week;
  const visits = view.visits ?? null;
  const words = visits ? VISITS_WORDS : WEEK_WORDS;
  const [playing, setPlaying] = useState<Playing | null>(null);
  const videoLead = useVideoLead();
  const corners = useMemo(() => doc.carte?.virages ?? [], [doc]);
  /** L'écart écrit à côté de chaque virage : face aux pilotes de mon niveau, ou depuis la semaine d'avant ici. */
  const cornerGap = (c: WeekCorner) => (visits ? cornerChange(visits, c.id) : (c.ecart_a_rythme_egal_s ?? null));
  // Le virage au plus grand écart est montré d'emblée : c'est celui à revoir.
  // Calculé à chaque bilan : les virages peuvent arriver après, quand l'analyse se termine.
  const [chosen, setCorner] = useState<string | null>(null);
  const slowest = [...corners].sort((a, b) => (cornerGap(b) ?? -Infinity) - (cornerGap(a) ?? -Infinity))[0];
  const corner = corners.some((c) => c.id === chosen) ? chosen : (slowest?.id ?? null);

  const races = useMemo(() => racesInOrder(doc), [doc]);
  const best = bestLapOfWeek(races);
  // La météo de chaque course, sous son numéro dans le graphique des chronos.
  const places = races.map((race, i) => ({ x: i + 1, finish: null, pace: null, ...view.places?.[race.course] }));
  const weathers = races.flatMap((race, i) => {
    const weather = view.weather[race.course];
    return weather ? [{ x: i + 1, weather }] : [];
  });
  /** Un clic sur mon meilleur chrono d'une course ouvre la vidéo de ce tour, du début à la fin. */
  const bestLapAction = ({ x }: { x: number }) => {
    const race = races[x - 1];
    const video = pickVideo(race?.best_lap_videos);
    if (!race || !video) return null;
    const title = `Mon meilleur tour, ${formatLapTime(race.meilleur_tour_s)}`;
    const subtitle = [race.date ? formatDateTime(race.date) : null, race.best_lap_n != null ? `tour ${race.best_lap_n}` : null].filter(Boolean).join(', ');
    return { label: `Voir ce tour, ${subtitle}`, onClick: () => open(title, video, subtitle, undefined, 0) };
  };
  const volume = volumeOf(doc);
  const info = doc.semaine;
  const track = trackLabel(info.circuit?.nom_affiche) ?? 'Circuit';
  const car = info.voiture?.nom ?? '';
  const category = categoryName(info);

  const open = (title: string, video: WeekVideo | null | undefined, subtitle?: string, from?: Playing['from'], lead = videoLead) => {
    if (!video) return;
    setPlaying({ title, ...(subtitle ? { subtitle } : {}), ...(from ? { from } : {}), segments: [momentSegment(video, mediaUrl, lead)] });
  };

  const compared = new Map((doc.comparaison?.virages ?? []).map((v) => [v.virage, v.courses ?? 0]));
  const mapCorners: TrackMapCorner[] = corners.map((c) => {
    const gap = cornerGap(c);
    const againstMyLevel = gap === null ? 'pas de pilote de mon niveau à comparer' : `${formatGap(gap)} par passage face aux pilotes de mon niveau`;
    return {
      id: c.id,
      progress: c.apex_pct,
      span: [c.debut_pct, c.fin_pct],
      // D'une semaine à l'autre, seul un écart net est écrit : les autres se lisent au survol.
      ...(visits && gap === null ? {} : { value: formatGap(gap) }),
      tone: visits ? gapTone(gap) : cornerTone(gap, compared.get(c.id) ?? 0),
      selected: c.id === corner,
      description: `${cornerHeading(c.id, c.nom)} : ${visits ? cornerChangeText(visits, c.id) : againstMyLevel}`,
      onSelect: () => {
        setCorner(c.id);
      },
    };
  });
  const events = useMemo(() => (visits ? { overtakes: bestOvertakes(doc), mistakes: [] } : mapEvents(doc)), [doc, visits]);
  const when = (date: string | null | undefined) => (date ? formatDateTime(date) : undefined);
  const marks: TrackMapMark[] = [
    ...events.overtakes.map((o): TrackMapMark => {
      const video = pickVideo(o.videos);
      const title = overtakeTitle(o);
      return {
        id: o.id,
        x: o.carte.x,
        y: o.carte.y,
        ...overtakeMark(o),
        description: [title, when(o.date)].filter(Boolean).join(', '),
        ...(video ? { onSelect: () => open(title, video, when(o.date), { side: 'map', id: o.id }) } : {}),
      };
    }),
    ...events.mistakes.map(({ mistake: m, placesLost }): TrackMapMark => {
      const video = pickVideo(m.videos);
      const title = mistakeTitle(m, placesLost);
      return {
        id: m.id,
        x: m.map.x,
        y: m.map.y,
        shape: 'diamond',
        tone: 'incident',
        description: [title, when(m.date)].filter(Boolean).join(', '),
        ...(video ? { onSelect: () => open(title, video, when(m.date), { side: 'map', id: m.id }) } : {}),
      };
    }),
  ];

  // Seulement ce qu'on voit sur la carte. Avec toutes mes semaines, le titre dit déjà ce que valent les écarts.
  const overtakeLegend = { label: words.overtakes, marker: 'up', tone: 'gain' } as const;
  const mapLegend = [
    ...(mapCorners.length > 0 && !visits ? [CORNER_LEGEND] : []),
    ...[overtakeLegend, ...MARK_LEGEND].filter((item) => marks.some((mark) => mark.shape === item.marker && mark.tone === item.tone)),
  ];

  const selected = corners.find((c) => c.id === corner) ?? null;
  const passages = corner ? passagesOf(doc, corner) : [];
  const shown = passages;
  const passageRows: PassageRow[] = shown.map((p) => {
    const video = pickVideo(p.videos);
    const label = passageLabel(p);
    return {
      id: p.id,
      label,
      lost: p.ecart_meilleur_s ?? 0,
      // Son jour et son tour : sa ligne, mise en évidence dans la liste à droite, les dit déjà.
      ...(video ? { onPlay: () => open(`Mon passage ${atCorner(corner ?? '', selected?.nom)}`, video, undefined, { side: 'passages', id: p.id }) } : {}),
    };
  });

  // À droite dans le lecteur : la carte ou la liste d'où vient la vidéo, l'élément ouvert en évidence, les autres
  // toujours à un clic. Les virages ne font qu'y situer les repères.
  const from = playing?.from;
  const playerLayers: PlayerLayer[] = !from
    ? []
    : from.side === 'passages'
      ? [
          {
            id: 'passages',
            label: 'Mes passages',
            place: 'side',
            content: <PassageList rows={passageRows.map((row) => ({ ...row, selected: row.id === from.id }))} bars={false} label="Mes passages" />,
          },
        ]
      : view.map
        ? [
            {
              id: 'map',
              label: 'Carte',
              place: 'side',
              content: (
                <TrackMap
                  size="overlay"
                  points={view.map.points}
                  corners={mapCorners.map(({ id, progress, span, description }) => ({ id, progress, ...(span ? { span } : {}), tone: 'neutral', description }))}
                  marks={marks.map((mark) => ({ ...mark, selected: mark.id === from.id }))}
                  label={words.playerMapLabel}
                />
              ),
            },
          ]
        : [];

  const action = doc.action_de_la_semaine ?? null;
  const summary = useMemo(() => summarySegments(doc.montage?.moments ?? [], mediaUrl), [doc]);
  const shownWeek = weeks.find((w) => w.key === view.key);
  // Seulement quand je suis revenu sur ce circuit avec cette voiture. La page web privée n'a pas cette vue.
  const visitCount = visits?.weeks.length ?? shownWeek?.visits ?? 1;
  const gathered =
    visitCount > 1 && !isRemote
      ? { label: `Mes ${formatNumber(visitCount)} semaines ici`, on: visits !== null, onToggle: () => (shownWeek ? onOpenVisits(shownWeek.combo) : onCloseVisits()) }
      : undefined;

  return (
    <Stack>
      <PageHeader
        title={[track, car].filter(Boolean).join(' · ')}
        {...(category ? { context: category } : {})}
        filters={
          <>
            {summary.length > 0 && (
              <Button
                variant="primary"
                onClick={() => setPlaying({ title: words.summary, subtitle: [track, shownWeek?.season_week ? weekLabel(shownWeek) : null].filter(Boolean).join(' · '), segments: summary })}
              >
                {`${words.summary} · ${formatDuration(doc.montage?.duree_s)}`}
              </Button>
            )}
            {weeks.length > 0 && (
              <FilterMenu
                label="Semaine"
                options={weekChoices(weeks)}
                value={view.key}
                onChange={onOpenWeek}
                always={{ detail: shownWeek?.season_week ? seasonWeekDate(shownWeek.season_week) : undefined }}
                beside={gathered}
              />
            )}
          </>
        }
      />
      <Facts label={words.facts} size="lg">
        <Fact icon="flag" name="Courses">
          {formatNumber(info.nb_courses)}
        </Fact>
        {volume && (
          <Fact icon="laps" name="Tours">
            {formatNumber(volume.laps)}
          </Fact>
        )}
        {volume && (
          <Fact icon="distance" name="Distance">
            {`${formatNumber(volume.km)} km`}
          </Fact>
        )}
        {best && (
          <Fact
            icon="clock"
            tone="best-lap"
            name="Mon meilleur tour"
            detail={
              best.gap == null
                ? words.bestLap
                : `${words.bestLap}. Écart au meilleur tour de cette course, pilotes de ma classe : ${formatGap(best.gap)}`
            }
          >
            {formatLapTime(best.time)}
          </Fact>
        )}
      </Facts>
      <Grid columns={2} wideFirst>
        <Card
          title={visits ? visitsMapTitle(visits) : 'Ma semaine sur le circuit'}
          info={words.mapInfo}
          action={<Legend items={mapLegend} label="Légende de la carte" />}
        >
          {view.map ? (
            <TrackMap points={view.map.points} corners={mapCorners} marks={marks} size="large" label={words.mapLabel} />
          ) : (
            <EmptyState title="Le tracé de ce circuit n’a pas pu être dessiné." />
          )}
        </Card>
        <Stack>
          <Card
            title={
              selected ? (
                <>
                  Mes passages <CornerPlace id={selected.id} name={selected.nom} />, du meilleur au pire
                </>
              ) : (
                'Mes passages'
              )
            }
            info={words.passagesInfo}
            action={
              !visits && selected?.ecart_a_rythme_egal_s != null ? (
                <span>
                  Face aux pilotes de mon niveau : <strong>{formatGap(selected.ecart_a_rythme_egal_s)}</strong> par passage
                </span>
              ) : undefined
            }
          >
            {passageRows.length > 0 ? (
              <>
                <PassageList rows={passageRows} label={`Mes passages ${atCorner(corner ?? '', selected?.nom)}`} />
              </>
            ) : (
              <EmptyState title="Aucun passage à montrer." />
            )}
          </Card>
          {action && (
            <Card title={words.action}>
              <Facts label="Le moment">
                <Fact icon={{ shape: <MomentShape kind={momentKind({ kind: action.kind })} /> }} name={momentTitle(action)}>
                  {momentTitle({ ...action, tour: null })}
                </Fact>
                {action.tour != null && (
                  <Fact icon="laps" name="Tour">
                    {formatNumber(action.tour)}
                  </Fact>
                )}
                {action.date && (
                  <Fact icon="calendar" name="Course">
                    {formatDateTime(action.date)}
                  </Fact>
                )}
              </Facts>
              {action.video && (
                <Button onClick={() => setPlaying({ title: momentTitle(action), ...(action.date ? { subtitle: formatDateTime(action.date) } : {}), segments: summarySegments([action], mediaUrl) })}>
                  Voir le moment
                </Button>
              )}
            </Card>
          )}
        </Stack>
      </Grid>
      <Card
        title="Mes chronos, course par course"
        info="Un point par course. Tour moyen : la moyenne de mes tours propres (sans incident ni sortie de piste). Météo de chaque course : la flèche montre où va le vent, le nord en haut, plus longue quand il souffle fort ; puis la température de la piste et celle de l’air."
      >
        <Chart
          title="Mes chronos, course par course"
          hideTitle
          x={{ kind: 'number', label: 'Course', integer: true, hideLabel: true, ...(visits ? { groups: visitGroups(visits, races) } : {}) }}
          y={{ unit: 'min:s', format: (v) => formatLapTime(v, 1), formatPoint: (v) => formatLapTime(v, 2), formatValue: (v) => formatLapTime(v), tickCount: 3 }}
          series={[
            { id: 'best', name: 'Meilleur tour', tone: 'main', action: bestLapAction, points: races.flatMap((r) => (r.meilleur_tour_s != null ? [{ x: races.indexOf(r) + 1, y: r.meilleur_tour_s }] : [])) },
            { id: 'mean', name: 'Tour moyen', tone: 'blue', points: races.flatMap((r) => (r.tour_moyen_s != null ? [{ x: races.indexOf(r) + 1, y: r.tour_moyen_s }] : [])) },
          ]}
          showValues
          height={220}
          xRows={weatherRows(weathers)}
        />
      </Card>
      {!visits && places.some((place) => place.pace !== null) && (
        <Card
          title="Ma place, course par course"
          info="Rond creux : ma place si seul le rythme comptait, mon tour médian face à celui des pilotes de ma classe, sans le premier tour ni les tours avec arrêt au stand. Rond plein : ma place à l’arrivée. Trait vert, j’ai fini mieux que mon rythme ; rouge, moins bien."
        >
          <PlaceGapChart title="Ma place, course par course" races={places} />
        </Card>
      )}
      {playing && <VideoDialog title={playing.title} {...(playing.subtitle ? { subtitle: playing.subtitle } : {})} segments={playing.segments} layers={playerLayers} onClose={() => setPlaying(null)} />}
    </Stack>
  );
}
