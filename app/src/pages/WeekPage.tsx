// Page « La semaine », validée avec Quentin sur la maquette (spec de l'appli, section La semaine) : le
// condensé d'une semaine de course (même circuit, même voiture). En haut la semaine en chiffres ; la carte
// du circuit avec mes virages (zones, écart face aux pilotes de mon niveau) et mes moments, au mètre près,
// sur toute la piste ; mes passages dans le virage choisi ; mes chronos course après course.
// Un clic sur un moment ou un passage ouvre sa vidéo par-dessus la page, quelques secondes avant.
import { useMemo, useState } from 'react';
import {
  Button,
  Card,
  Chart,
  DataTable,
  EmptyState,
  Grid,
  Legend,
  PageHeader,
  PassageList,
  Select,
  Stack,
  Stat,
  StatRow,
  TrackMap,
  VideoDialog,
  Wind,
  type LegendItem,
  type PassageRow,
  type TrackMapCorner,
  type TrackMapMark,
} from '@/components';
import { mediaUrl, useVideoLead, useWeek, useWeeks, type WeekView } from '@/lib/api';
import {
  formatDate,
  formatDateTime,
  formatDuration,
  formatGap,
  formatLapTime,
  formatNumber,
  formatTemperature,
  MISSING,
  gapTone,
} from '@/lib/format';
import { MISTAKE_LEGEND_LABEL, type VideoSegment } from '@/lib/race';
import {
  bestLapOfWeek,
  cornerTone,
  momentSegment,
  momentTitle,
  overtakeTitle,
  passageLabel,
  passagesOf,
  pickVideo,
  mapEvents,
  mistakeTitle,
  racesInOrder,
  summarySegments,
  volumeOf,
  type WeekVideo,
} from '@/lib/week';

const MAP_LEGEND: readonly LegendItem[] = [
  { label: 'virage plus rapide que mon niveau', marker: 'circle', tone: 'gain' },
  { label: 'plus lent', marker: 'circle', tone: 'loss' },
  { label: 'pareil', marker: 'circle', tone: 'neutral' },
  { label: 'je dépasse', marker: 'up', tone: 'gain' },
  { label: 'je suis dépassé', marker: 'down', tone: 'loss' },
  { label: MISTAKE_LEGEND_LABEL, marker: 'diamond', tone: 'incident' },
];


/** Une vidéo à ouvrir par-dessus la page. */
interface Playing {
  title: string;
  subtitle?: string;
  segments: VideoSegment[];
}

export interface WeekPageProps {
  /** Semaine demandée par l'adresse ; `null` : la plus récente. */
  weekKey: string | null;
  onOpenWeek: (key: string) => void;
}

export function WeekPage({ weekKey, onOpenWeek }: WeekPageProps) {
  const weeks = useWeeks();
  const latest = weeks.status === 'ready' ? (weeks.data.weeks[0]?.key ?? null) : null;
  const key = weekKey ?? latest;
  const week = useWeek(key);

  if (weeks.status === 'error' || week.status === 'error') {
    const kind = weeks.status === 'error' ? weeks.kind : week.status === 'error' ? week.kind : 'unreadable';
    return (
      <>
        <PageHeader title="La semaine" />
        {kind === 'offline' ? (
          <EmptyState title="L’appli ne trouve pas ses données.">
            Le serveur des données ne répond pas : le lancer avec python -m iretro.server.
          </EmptyState>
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

function rangeLabel(from: string, to: string): string {
  const a = new Date(from);
  const b = new Date(to);
  const day = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: 'numeric' });
  const sameDay = a.toDateString() === b.toDateString();
  return sameDay ? formatDate(a, 'day-month') : `du ${day.format(a)} au ${day.format(b)} ${formatDate(b, 'month')}`;
}

function WeekContent({
  view,
  weeks,
  onOpenWeek,
}: {
  view: WeekView;
  weeks: { key: string; track?: string | null; car?: string | null; from: string; to: string }[];
  onOpenWeek: (key: string) => void;
}) {
  const doc = view.week;
  const [playing, setPlaying] = useState<Playing | null>(null);
  const videoLead = useVideoLead();
  const corners = useMemo(() => doc.carte?.virages ?? [], [doc]);
  // Le virage le plus lent face aux pilotes de mon niveau est montré d'emblée : c'est celui à revoir.
  const [corner, setCorner] = useState<string | null>(() => {
    const slowest = [...corners].sort((a, b) => (b.ecart_a_rythme_egal_s ?? -Infinity) - (a.ecart_a_rythme_egal_s ?? -Infinity))[0];
    return slowest?.id ?? corners[0]?.id ?? null;
  });

  const races = useMemo(() => racesInOrder(doc), [doc]);
  const best = bestLapOfWeek(races);
  // La météo de chaque course, numérotée comme les points du graphique des chronos.
  const weatherRows = races.flatMap((race, i) => {
    const weather = view.weather[race.course];
    return weather ? [{ id: race.course, number: i + 1, date: race.date, weather }] : [];
  });
  const rained = weatherRows.some((row) => (row.weather.rain_pct ?? 0) > 0);
  const volume = volumeOf(doc);
  const info = doc.semaine;
  const track = info.circuit?.nom_affiche ?? 'Circuit';
  const car = info.voiture?.nom ?? '';
  const category = info.categorie ?? '';

  const open = (title: string, video: WeekVideo | null | undefined, subtitle?: string) => {
    if (!video) return;
    setPlaying({ title, ...(subtitle ? { subtitle } : {}), segments: [momentSegment(video, mediaUrl, videoLead)] });
  };

  const mapCorners: TrackMapCorner[] = corners.map((c) => {
    const gap = c.ecart_a_rythme_egal_s ?? null;
    return {
      id: c.id,
      progress: c.apex_pct,
      span: [c.debut_pct, c.fin_pct],
      value: formatGap(gap),
      tone: cornerTone(gap),
      selected: c.id === corner,
      description:
        gap == null
          ? `${c.id} : pas de pilote de mon niveau à comparer`
          : `${c.id} : ${formatGap(gap)} par passage face aux pilotes de mon niveau`,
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
        shape: o.gagne ? 'up' : 'down',
        tone: o.gagne ? 'gain' : 'loss',
        description: [title, when(o.date)].filter(Boolean).join(', '),
        ...(video ? { onSelect: () => open(title, video, when(o.date)) } : {}),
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
        ...(video ? { onSelect: () => open(title, video, when(m.date)) } : {}),
      };
    }),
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
      ...(video ? { onPlay: () => open(`Mon passage au ${corner}`, video, label) } : {}),
    };
  });

  const action = doc.action_de_la_semaine ?? null;
  const summary = useMemo(() => summarySegments(doc.montage?.moments ?? [], mediaUrl), [doc]);
  const weekOptions = weeks.map((w) => ({
    id: w.key,
    label: `${w.track ?? 'Circuit'}, ${rangeLabel(w.from, w.to)}${w.car ? ` · ${w.car}` : ''}`,
  }));

  return (
    <Stack>
      <PageHeader
        title={[track, car].filter(Boolean).join(' · ')}
        context={[category, rangeLabel(info.du ?? '', info.au ?? '')].filter(Boolean).join(' · ')}
        filters={
          <>
            {summary.length > 0 && (
              <Button
                variant="primary"
                onClick={() => setPlaying({ title: 'Résumé de la semaine', subtitle: [track, rangeLabel(info.du ?? '', info.au ?? '')].join(' · '), segments: summary })}
              >
                {`Résumé de la semaine · ${formatDuration(doc.montage?.duree_s)}`}
              </Button>
            )}
            {weekOptions.length > 0 && <Select label="Semaine" options={weekOptions} value={view.key} onChange={onOpenWeek} />}
          </>
        }
      />
      <StatRow>
        <Stat label="Courses" value={formatNumber(info.nb_courses)} />
        {volume && <Stat label="Tours" value={formatNumber(volume.laps)} />}
        {volume && <Stat label="Distance" value={`${formatNumber(volume.km)} km`} />}
        {best && <Stat label="Mon meilleur tour" value={formatLapTime(best.time)} />}
        {best && best.gap != null && (
          <Stat
            label="Écart au meilleur tour"
            value={formatGap(best.gap)}
            tone={gapTone(best.gap)}
            info="Mon meilleur tour de la semaine comparé au meilleur tour de sa course, pilotes de ma classe."
          />
        )}
      </StatRow>
      <Grid columns={2} align="start">
        <Card
          title="Ma semaine sur le circuit"
          info="Zones : mon écart par passage dans chaque virage face aux pilotes de mon niveau (tours propres). Repères : mes dépassements, ceux que je subis et mes erreurs, là où ils ont eu lieu ; un pilote qui me passe pendant mon erreur compte dans l’erreur. Cachés : les sorties de piste sans perte, les voitures en difficulté que je double, sauf si j’évite leur incident. Un clic sur un repère ouvre la vidéo, sur un virage mes passages."
          action={<Legend items={MAP_LEGEND} label="Légende de la carte" />}
        >
          {view.map ? (
            <TrackMap points={view.map.points} corners={mapCorners} marks={marks} size="large" label="Carte du circuit : mes virages face aux pilotes de mon niveau, mes dépassements et mes erreurs de la semaine" />
          ) : (
            <EmptyState title="Le tracé de ce circuit n’a pas pu être dessiné." />
          )}
        </Card>
        <Stack>
          <Card
            title={selected ? `Mes passages au ${selected.id}, du meilleur au pire` : 'Mes passages'}
            info="Mon temps dans ce virage à chaque passage de la semaine, comparé à mon meilleur passage. Le bouton ouvre la vidéo du passage."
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
                <PassageList rows={passageRows} label={`Mes passages au ${corner}`} />
              </>
            ) : (
              <EmptyState title="Aucun passage à montrer." />
            )}
          </Card>
          {action && (
            <Card title="Moment de la semaine">
              <p>{momentTitle(action)}</p>
              {action.date && <p>{formatDateTime(action.date)}</p>}
              {action.video && (
                <Button onClick={() => open(momentTitle(action), action.video, action.date ? formatDateTime(action.date) : undefined)}>
                  Voir le moment
                </Button>
              )}
            </Card>
          )}
        </Stack>
      </Grid>
      <Card
        title="Mes chronos, course par course"
        info="Un point par course. Tour moyen : la moyenne de mes tours propres (le verdict d’iRacing : pas d’incident ni de sortie de piste)."
      >
        <Chart
          title="Mes chronos, course par course"
          hideTitle
          x={{ kind: 'number', label: 'Course', integer: true }}
          y={{ unit: 'min:s', format: (v) => formatLapTime(v, 1), formatPoint: (v) => formatLapTime(v, 2), tickCount: 3 }}
          series={[
            { id: 'best', name: 'Meilleur tour', tone: 'main', points: races.flatMap((r) => (r.meilleur_tour_s != null ? [{ x: races.indexOf(r) + 1, y: r.meilleur_tour_s }] : [])) },
            { id: 'mean', name: 'Tour moyen', tone: 'blue', points: races.flatMap((r) => (r.tour_moyen_s != null ? [{ x: races.indexOf(r) + 1, y: r.tour_moyen_s }] : [])) },
          ]}
          pointMeaning="1 point = 1 course"
          showValues
          describeX={(x) => {
            const date = races[x - 1]?.date;
            return date ? formatDateTime(date) : undefined;
          }}
          height={220}
        />
      </Card>
      {weatherRows.length > 0 && (
        <Card title="La météo de chaque course">
          <DataTable
            caption="La météo de chaque course"
            rows={weatherRows}
            rowKey={(row) => row.id}
            columns={[
              { id: 'race', header: 'Course', numeric: true, cell: (row) => row.number },
              { id: 'date', header: 'Date', cell: (row) => formatDateTime(row.date) },
              {
                id: 'wind',
                header: 'Vent',
                info: 'Le vent qu’iRacing annonce pour la course, qui peut varier en roulant. La flèche montre où il va, le nord en haut comme sur la carte.',
                cell: (row) => <Wind kmh={row.weather.wind_kmh} fromDeg={row.weather.wind_from_deg} />,
              },
              { id: 'track', header: 'Piste', info: 'Moyenne pendant la course.', numeric: true, cell: (row) => formatTemperature(row.weather.track_c) },
              { id: 'air', header: 'Air', info: 'Moyenne pendant la course, à défaut la valeur annoncée.', numeric: true, cell: (row) => formatTemperature(row.weather.air_c) },
              ...(rained ? [{ id: 'rain', header: 'Pluie', numeric: true, cell: (row: (typeof weatherRows)[number]) => row.weather.rain_pct === null ? MISSING : `${Math.round(row.weather.rain_pct)}\u00a0%` }] : []),
            ]}
          />
        </Card>
      )}
      {playing && <VideoDialog title={playing.title} {...(playing.subtitle ? { subtitle: playing.subtitle } : {})} segments={playing.segments} onClose={() => setPlaying(null)} />}
    </Stack>
  );
}
