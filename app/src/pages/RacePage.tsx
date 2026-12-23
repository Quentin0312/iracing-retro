// Page « Une course » : l'en-tête en icônes, puis le lecteur, au centre, avec la carte, mes moments et ma place
// dans l'image (demande de Quentin du 22/12). Dessous, l'analyse : la régularité, mes virages face aux pilotes
// de mon niveau, et mon chrono face au vainqueur, tour par tour, avec le contexte de chaque tour. Le tableau de
// mes tours s'ouvre à la demande, depuis l'en-tête.
import { useEffect, useMemo, useState } from 'react';
import {
  Button,
  Card,
  Chart,
  EmptyState,
  Grid,
  LapSpread,
  Legend,
  PageHeader,
  Section,
  Select,
  Stack,
  Stat,
  StatRow,
  TrackMap,
  type LegendItem,
} from '@/components';
import type { IndexDoc, RaceViewDoc } from '@/formats/generated';
import { useRace, useRaces } from '@/lib/api';
import { cornerHeading, cornerName } from '@/lib/corners';
import { formatDateTime, formatGap, formatLapTime, formatNumber, formatSeconds, gapTone } from '@/lib/format';
import type { VideoSeek } from '@/lib/player/usePlayback';
import { MISTAKE_LEGEND_LABEL, PASSED_LEGEND_LABEL } from '@/lib/race';
import { cornerTone, exclusionReason, SAME_GAP_S, STEADY_BAND_S, steadyLaps, winnerComparison } from '@/lib/raceLaps';
import { LapsDialog } from './race/LapsDialog';
import { RaceFacts } from './race/RaceFacts';
import { RacePlayer } from './race/RacePlayer';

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
  const { laps } = race;
  const bestLap = laps.find((lap) => lap.best);
  const [lapsOpen, setLapsOpen] = useState(false);
  const [seek, setSeek] = useState<VideoSeek | null>(null);

  const corners = useMemo(
    () =>
      race.corners.flatMap((c) =>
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
      ),
    [race.corners],
  );

  // Bas de page : régularité sur mes tours, virages face aux pilotes de mon niveau, vainqueur.
  // Régularité : tous mes tours chronométrés hors départ et stand ; les tours propres font la moyenne.
  const spreadLaps = laps.filter((lap): lap is typeof lap & { time_s: number } => lap.n > 1 && !lap.pit && lap.time_s != null);
  const steady = steadyLaps(laps);
  const steadyTimes = steady.map((lap) => lap.time_s);
  const steadyBest = steadyTimes.length > 0 ? Math.min(...steadyTimes) : null;
  const steadyWorst = steadyTimes.length > 0 ? Math.max(...steadyTimes) : null;
  const steadyMean = steadyTimes.length > 0 ? steadyTimes.reduce((a, v) => a + v, 0) / steadyTimes.length : null;
  const sectorCount = Math.max(0, ...laps.map((l) => l.sectors_s.length));
  const bestSectors = Array.from({ length: sectorCount }, (_, k) =>
    laps.find((lap) => lap.best_sectors[k])?.sectors_s[k] ?? null,
  );
  // Tour théorique : mes meilleurs secteurs réunis (les cases bleues du tableau).
  const knownSectors = bestSectors.filter((v): v is number => v != null);
  const theoretical = knownSectors.length > 0 && knownSectors.length === bestSectors.length ? knownSectors.reduce((a, v) => a + v, 0) : null;
  const steadyInfo =
    'Chaque point est un tour, placé selon son temps (sans le départ ni un arrêt au stand). En rouge : pas propre selon iRacing (sortie de piste ou incident, même à 0x) ; le détail au survol. La moyenne et sa zone ne comptent que les tours propres. Un tour bien plus lent que les autres est écrit sous le graphique, pour garder l’échelle lisible. Le losange : mon tour théorique (mes meilleurs secteurs réunis).';
  const levelInfo = `Mon temps médian dans chaque virage comparé à celui des pilotes de ma classe, ramenés à mon rythme sur le tour. Passages propres seulement. Gris : moins de ${formatSeconds(SAME_GAP_S)} d’écart.`;
  const comparison = winnerComparison(race);
  const winnerLegend = WINNER_LEGEND.filter((item) => item.shown(comparison)).map(({ label, marker, tone }) => ({ label, marker, tone }));
  const behindWinner =
    race.field.my_mean_lap_s != null && race.winner?.mean_lap_s != null ? race.field.my_mean_lap_s - race.winner.mean_lap_s : null;
  const behindBest = bestLap?.time_s != null && race.field.best_lap_s != null ? bestLap.time_s - race.field.best_lap_s : null;

  const raceOptions = races.courses.map((c) => ({ id: c.id, label: `${c.circuit ?? c.id}, ${formatDateTime(c.date)}` }));

  return (
    <Stack>
      <PageHeader
        back={{ label: 'Mes courses', onClick: onBack }}
        title={[race.track, race.car].filter(Boolean).join(' · ') || race.id}
        context={formatDateTime(race.date)}
        filters={
          raceOptions.length > 1 ? <Select label="Course" hideLabel options={raceOptions} value={race.id} onChange={onOpenRace} /> : undefined
        }
      />
      <RaceFacts race={race} onLaps={() => setLapsOpen(true)} />
      <RacePlayer race={race} seek={seek} />
      {lapsOpen && (
        <LapsDialog
          race={race}
          onClose={() => setLapsOpen(false)}
          onPlay={(lap) => {
            setLapsOpen(false);
            setSeek((previous) => ({ t: lap.start_s ?? 0, key: (previous?.key ?? 0) + 1 }));
          }}
        />
      )}
      <Section title="Mes tours sur cette course">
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
                <TrackMap
                  points={race.map.points}
                  corners={corners}
                  label={`Carte des virages, écart par tour face aux pilotes de mon niveau : ${race.corners
                    .map((c) => `${cornerName(c.id, c.name)} ${formatGap(c.gap_s)}`)
                    .join(', ')}`}
                />
              </Stack>
            ) : (
              <EmptyState
                title={
                  race.map && race.corners.length > 0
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
