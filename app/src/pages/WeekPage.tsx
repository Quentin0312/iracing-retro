// Page « La semaine », validée avec Quentin sur la maquette (spec de l'appli, section La semaine) : le
// condensé d'une semaine de course (même circuit, même voiture). En haut la semaine en chiffres ; la carte
// du circuit avec mes virages (zones, écart face aux pilotes de mon niveau) et mes moments, au mètre près,
// sur toute la piste ; mes passages dans le virage choisi ; mes chronos course après course.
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
  trackLabel,
} from '@/lib/format';
import { seasonWeekDate } from '@/lib/seasonWeek';
import type { VideoSegment } from '@/lib/player/playlist';
import { MISTAKE_LEGEND_LABEL, momentKind } from '@/lib/race';
import { categoryName } from '@/lib/races';
import {
  bestLapOfWeek,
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
  volumeOf,
  weekChoices,
  weekLabel,
  weatherRows,
  type WeekItem,
  type WeekVideo,
} from '@/lib/week';

const CORNER_LEGEND: LegendItem = { label: 'écart à mon niveau', marker: 'corner', tone: 'muted' };
const MARK_LEGEND: readonly (LegendItem & Pick<TrackMapMark, 'tone'>)[] = [
  { label: 'je dépasse', marker: 'up', tone: 'gain' },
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
  return <WeekContent key={week.data.key} view={week.data} weeks={weeks.data.weeks} onOpenWeek={onOpenWeek} />;
}

function WeekContent({
  view,
  weeks,
  onOpenWeek,
}: {
  view: WeekView;
  weeks: WeekItem[];
  onOpenWeek: (key: string) => void;
}) {
  const doc = view.week;
  const [playing, setPlaying] = useState<Playing | null>(null);
  const videoLead = useVideoLead();
  const corners = useMemo(() => doc.carte?.virages ?? [], [doc]);
  // Le virage le plus lent face aux pilotes de mon niveau est montré d'emblée : c'est celui à revoir.
  // Calculé à chaque bilan : les virages peuvent arriver après, quand l'analyse se termine.
  const [chosen, setCorner] = useState<string | null>(null);
  const corner = useMemo(() => {
    if (corners.some((c) => c.id === chosen)) return chosen;
    const slowest = [...corners].sort((a, b) => (b.ecart_a_rythme_egal_s ?? -Infinity) - (a.ecart_a_rythme_egal_s ?? -Infinity))[0];
    return slowest?.id ?? null;
  }, [corners, chosen]);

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
    const gap = c.ecart_a_rythme_egal_s ?? null;
    return {
      id: c.id,
      progress: c.apex_pct,
      span: [c.debut_pct, c.fin_pct],
      value: formatGap(gap),
      tone: cornerTone(gap, compared.get(c.id) ?? 0),
      selected: c.id === corner,
      description:
        gap == null
          ? `${cornerHeading(c.id, c.nom)} : pas de pilote de mon niveau à comparer`
          : `${cornerHeading(c.id, c.nom)} : ${formatGap(gap)} par passage face aux pilotes de mon niveau`,
      onSelect: () => {
        setCorner(c.id);
      },
    };
  });
  const events = useMemo(() => mapEvents(doc), [doc]);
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

  // Seulement ce qu'on voit sur la carte cette semaine.
  const mapLegend = [...(mapCorners.length > 0 ? [CORNER_LEGEND] : []), ...MARK_LEGEND.filter((item) => marks.some((mark) => mark.shape === item.marker && mark.tone === item.tone))];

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
                  label="Carte de la semaine : le moment ouvert et les autres"
                />
              ),
            },
          ]
        : [];

  const action = doc.action_de_la_semaine ?? null;
  const summary = useMemo(() => summarySegments(doc.montage?.moments ?? [], mediaUrl), [doc]);
  const shownWeek = weeks.find((w) => w.key === view.key);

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
                onClick={() => setPlaying({ title: 'Résumé de la semaine', subtitle: [track, shownWeek?.season_week ? weekLabel(shownWeek) : null].filter(Boolean).join(' · '), segments: summary })}
              >
                {`Résumé de la semaine · ${formatDuration(doc.montage?.duree_s)}`}
              </Button>
            )}
            {weeks.length > 0 && (
              <FilterMenu
                label="Semaine"
                options={weekChoices(weeks)}
                value={view.key}
                onChange={onOpenWeek}
                always={{ detail: shownWeek?.season_week ? seasonWeekDate(shownWeek.season_week) : undefined }}
              />
            )}
          </>
        }
      />
      <Facts label="Ma semaine" size="lg">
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
                ? 'Mon meilleur tour de la semaine'
                : `Mon meilleur tour de la semaine. Écart au meilleur tour de cette course, pilotes de ma classe : ${formatGap(best.gap)}`
            }
          >
            {formatLapTime(best.time)}
          </Fact>
        )}
      </Facts>
      <Grid columns={2} wideFirst>
        <Card
          title="Ma semaine sur le circuit"
          info="Zones : mon écart par passage dans chaque virage face aux pilotes de mon niveau (tours propres). Repères : mes dépassements, ceux que je subis et mes erreurs, là où ils ont eu lieu ; un pilote qui me passe pendant mon erreur compte dans l’erreur. Cachés : les sorties de piste sans perte, les voitures en difficulté que je double, sauf si j’évite leur incident. Un clic sur un repère ouvre la vidéo, sur un virage mes passages."
          action={<Legend items={mapLegend} label="Légende de la carte" />}
        >
          {view.map ? (
            <TrackMap points={view.map.points} corners={mapCorners} marks={marks} size="large" label="Carte du circuit : mes virages face aux pilotes de mon niveau, mes dépassements et mes erreurs de la semaine" />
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
            info="Mon temps dans ce virage à chaque passage de la semaine, comparé à mon meilleur passage. Barre pleine : 1 s ou plus. Le bouton ouvre la vidéo du passage."
            action={
              selected?.ecart_a_rythme_egal_s != null ? (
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
            <Card title="Moment de la semaine">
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
        info="Un point par course. Tour moyen : la moyenne de mes tours propres (sans incident ni sortie de piste). Sous chaque course, le vent : la flèche montre où il va, le nord en haut, plus longue quand il souffle fort. Dessous, la température de la piste et celle de l’air."
      >
        <Chart
          title="Mes chronos, course par course"
          hideTitle
          x={{ kind: 'number', label: 'Course', integer: true, hideLabel: true }}
          y={{ unit: 'min:s', format: (v) => formatLapTime(v, 1), formatPoint: (v) => formatLapTime(v, 2), tickCount: 3 }}
          series={[
            { id: 'best', name: 'Meilleur tour', tone: 'main', action: bestLapAction, points: races.flatMap((r) => (r.meilleur_tour_s != null ? [{ x: races.indexOf(r) + 1, y: r.meilleur_tour_s }] : [])) },
            { id: 'mean', name: 'Tour moyen', tone: 'blue', points: races.flatMap((r) => (r.tour_moyen_s != null ? [{ x: races.indexOf(r) + 1, y: r.tour_moyen_s }] : [])) },
          ]}
          showValues
          height={220}
          xRows={weatherRows(weathers)}
        />
      </Card>
      {places.some((place) => place.pace !== null) && (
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
