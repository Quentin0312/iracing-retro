// Catalogue des composants : chaque brique de l'appli avec des données inventées.
// Page des développeurs (adresse #/catalogue), photographiée par les tests visuels en 1280 × 1024
// et 1920 × 1080. Un nouveau composant ou une nouvelle variante s'ajoute ici.
import { useState } from 'react';
import {
  AppShell,
  AppVersion,
  LapSpread,
  PassageList,
  PcGate,
  PhoneFilters,
  SignIn,
  StarToggle,
  VideoDialog,
  Button,
  Card,
  CornerDuel,
  CornerPlace,
  Chart,
  Checkbox,
  ConfirmDialog,
  DataTable,
  DrivingMap,
  EmptyState,
  Fact,
  Facts,
  FilterMenu,
  GapText,
  Grid,
  Inline,
  LapTimeText,
  Legend,
  MomentsFeed,
  MomentShape,
  MomentsLayer,
  PageHeader,
  PeriodSelect,
  PlacesText,
  PositionChange,
  PlaceGapChart,
  PositionChart,
  ProgressBar,
  RaceCard,
  RaceCardGrid,
  RaceTower,
  Section,
  Stack,
  Select,
  Stat,
  StatRow,
  TrackMap,
  VideoPlayer,
  Weather,
  type FeedItem,
  type PlayerLayer,
  type Column,
  type ChartLabel,
  type ChartPoint,
  type ChartSign,
} from '@/components';
import { formatDate, formatDateTime, formatGap, formatGapNumber, formatLapTime, formatNumber, formatSeconds, gapTone } from '@/lib/format';
import type { Period } from '@/lib/period';
import { ALL, bestLapDetail } from '@/lib/races';
import { seasonWeekOptions } from '@/lib/seasonWeek';
import { isResetAnswer, RESET_QUESTION } from '@/lib/analyses';
import {
  gapToBest,
  lapTimes,
  myAverageLap,
  NOW,
  positions,
  raceChapters,
  raceHighlights,
  raceMoments,
  racePlaces,
  races,
  raceVideo,
  trackCars,
  trackPoints,
  winnerAverageLap,
  type RaceRow,
} from './data';
import { inventedDriving } from './driving';

const COMBOS = [
  { id: 'all', label: 'Toutes mes courses' },
  { id: 'oulton', label: 'Oulton Park · BMW M4 GT3' },
] as const;

const RACE_LAYERS: readonly PlayerLayer[] = [
  {
    id: 'standing',
    label: 'Classement',
    place: 'corner',
    content: (
      <RaceTower
        ahead={{ position: 4, name: 'Lindqvist', gap: 0.42 }}
        me={{ position: 5, name: 'Moi' }}
        behind={{ position: 6, name: 'Keller', gap: 0.3 }}
        lap={{ n: 7, total: 15 }}
      />
    ),
  },
  { id: 'map', label: 'Carte', place: 'side', content: <TrackMap size="overlay" points={trackPoints} cars={trackCars} windFromDeg={303.7} label="Carte du circuit, ma voiture en P5" /> },
  { id: 'moments', label: 'Mes moments', place: 'bottom', content: <MomentsLayer moments={raceMoments} places={racePlaces} /> },
];

const slowest = [
  { id: 'V1', apex: 0.12, kmh: 150, span: [0, 0.25] as const },
  { id: 'V2', name: 'Shell Oils', apex: 0.37, kmh: 72, span: [0.25, 0.5] as const },
  { id: 'V3', name: 'Lodge', apex: 0.63, kmh: 66, span: [0.5, 0.75] as const },
  { id: 'V4', apex: 0.88, kmh: 128, span: [0.75, 1] as const },
];
const driving = inventedDriving(trackPoints, slowest, 5056);
const drivenCorners = slowest.map(({ apex, ...corner }) => ({ ...corner, progress: apex }));

const raceColumns: readonly Column<RaceRow>[] = [
  { id: 'date', header: 'Date', cell: (race) => formatDate(race.date) },
  { id: 'track', header: 'Circuit', cell: (race) => race.track },
  { id: 'car', header: 'Voiture', cell: (race) => race.car },
  { id: 'positions', header: 'Départ et arrivée', numeric: true, cell: (race) => <PositionChange start={race.start} finish={race.finish} /> },
  { id: 'best', header: 'Mon meilleur tour', numeric: true, cell: (race) => formatLapTime(race.bestLap) },
  {
    id: 'gap',
    header: 'Écart au meilleur de la course',
    info: 'Mon meilleur tour comparé au meilleur tour de la course, tous pilotes confondus.',
    numeric: true,
    cell: (race) => <GapText seconds={race.gapToBest} />,
  },
  { id: 'moments', header: 'Moments forts', numeric: true, cell: (race) => formatNumber(race.moments) },
];

/**
 * Mes tours face au vainqueur, avec chaque signe : je mets la pression (3), je suis sous pression (4), un dépassement (6),
 * une défense probable (11). Le 5 est une erreur, le 9 n'est pas propre et le 16 passe par le stand.
 */
const mySituations: Record<number, Omit<ChartPoint, 'x' | 'y' | 'label'> & Pick<ChartLabel, 'sign' | 'text'>> = {
  3: { sign: { shape: 'attack', hollow: true }, details: ['Je mets la pression 100 % du tour'] },
  4: { sign: { shape: 'defense', hollow: true }, details: ['Je suis sous pression 60 % du tour'] },
  5: { tone: 'incident', note: 'pas propre', text: 'sortie de piste', details: ['Sortie de piste'] },
  6: { sign: { shape: 'attack' }, details: ['Je dépasse Rossi, P5 à P4', 'Je mets la pression 70 % du tour'] },
  9: { tone: 'loss', note: 'pas propre : incident' },
  11: { sign: { shape: 'defense' }, details: ['Défense probable au virage 3, +0,31 s'] },
  16: { note: 'arrêt au stand', text: 'arrêt au stand', offScale: true },
};
const winnerSigns: Record<number, ChartSign> = { 7: { shape: 'attack' }, 8: { shape: 'defense', hollow: true }, 13: { shape: 'attack', hollow: true } };
const winnerLaps: readonly ChartPoint[] = [...lapTimes.filter((lap) => lap.x > 1).map((lap) => ({ x: lap.x, y: lap.x === 5 ? 91.8 : lap.y - 0.9 + (lap.x % 5) * 0.28 })), { x: 16, y: 91.72 }].map((lap) => {
  const sign = winnerSigns[lap.x];
  return sign ? { ...lap, label: { sign } } : lap;
});
const myLaps: readonly ChartPoint[] = [...lapTimes.filter((lap) => lap.x > 1), { x: 16, y: 196.24 }].map((lap) => {
  const { sign, text, ...point } = mySituations[lap.x] ?? {};
  const gap = lap.y - (winnerLaps.find((other) => other.x === lap.x)?.y ?? lap.y);
  return { ...lap, ...point, label: { value: formatGapNumber(gap), fullValue: formatGap(gap), tone: gapTone(gap, 1), ...(sign ? { sign } : {}), ...(text ? { text } : {}) } };
});
const cleanLaps = lapTimes.filter((lap) => lap.x !== 1 && lap.x !== 5);
const cleanAverage = cleanLaps.reduce((sum, lap) => sum + lap.y, 0) / cleanLaps.length;

const WEEKS = seasonWeekOptions([
  { year: 2027, season: 1, week: 1, start: '2026-12-15', end: '2026-12-21' },
  { year: 2026, season: 4, week: 13, start: '2026-12-08', end: '2026-12-14' },
]);

export function Catalogue() {
  const [period, setPeriod] = useState<Period>('month');
  const [combo, setCombo] = useState<(typeof COMBOS)[number]['id']>('all');
  const [week, setWeek] = useState<string>(ALL);
  const [pageWeek, setPageWeek] = useState<string>(WEEKS[0]?.id ?? ALL);
  const [racesOpen, setRacesOpen] = useState(true);
  const [shutdown, setShutdown] = useState(false);
  const [phoneMark, setPhoneMark] = useState<'overtake' | 'battle' | null>('battle');
  const [confirming, setConfirming] = useState(false);
  const [confirmingPlain, setConfirmingPlain] = useState(false);
  const [confirmingChallenge, setConfirmingChallenge] = useState(false);
  const [opened, setOpened] = useState<string | null>(null);
  const [dialog, setDialog] = useState(false);

  return (
    <AppShell
      name="Rétro iRacing"
      items={[{ id: 'catalogue', label: 'Catalogue' }]}
      current="catalogue"
      onNavigate={() => undefined}
    >
      <PageHeader
        context="Données inventées"
        title="Catalogue des composants"
        filters={
          <>
            <Select label="Circuit et voiture" options={COMBOS} value={combo} onChange={setCombo} />
            <PeriodSelect value={period} onChange={setPeriod} />
            <FilterMenu label="Semaine" options={WEEKS} value={week} onChange={setWeek} />
            <FilterMenu label="Semaine de la page" options={WEEKS} value={pageWeek} onChange={setPageWeek} always={{ detail: WEEKS.find((w) => w.id === pageWeek)?.detail }} />
          </>
        }
      />

      <Section title="Chiffres clés" subtitle="Stat et GapText dans une carte ; StatRow pour l'en-tête d'une course">
        <StatRow>
          <Stat label="Départ" value="P3" />
          <Stat label="Arrivée" value="P5" detail="P2 sur la ligne" />
          <Stat label="Tours" value="7" />
          <Stat label="Partants" value="11" />
        </StatRow>
        <Grid columns={3}>
          <Card
            title="Écart au meilleur de la course"
            info="Mon meilleur tour comparé au meilleur tour de la course, tous pilotes confondus."
            level={3}
          >
            <Stat
              label="Dernière course, Oulton Park"
              value={formatGap(0.37)}
              tone={gapTone(0.37)}
              size="lg"
              detail={
                <>
                  <GapText seconds={-0.84} /> depuis le 8 novembre
                </>
              }
            />
          </Card>
          <Card title="Mon meilleur tour" level={3}>
            <Stat label="Tour 9 sur 15" value={formatLapTime(91.842)} size="lg" detail="Tour théorique : 1:31.240" />
          </Card>
          <Card title="Virage 4" info="Mon temps moyen dans le virage comparé à mon meilleur passage." level={3}>
            <Stat label="Par tour, face à mon meilleur passage" value={formatGap(0.25)} tone={gapTone(0.25)} size="lg" detail="15 passages" />
          </Card>
        </Grid>
      </Section>

      <Section title="Graphiques" subtitle="un seul composant, Chart">
        <Grid columns={2}>
          <Card title="Mon écart au meilleur tour, course par course" level={3}>
            <Chart
              title="Mon écart au meilleur tour, course par course"
              hideTitle
              x={{ kind: 'time', period, end: NOW }}
              y={{ unit: 's', format: (v) => formatNumber(v, 1), formatValue: (v) => formatSeconds(v), includeZero: true }}
              series={[{ id: 'me', name: 'Moi', points: gapToBest }]}
            />
          </Card>
          <Card title="Mon tour moyen face au vainqueur" info="Tours propres seulement : sans incident, sans arrêt au stand." level={3}>
            <Chart
              title="Mon tour moyen face au vainqueur"
              hideTitle
              x={{ kind: 'time', period, end: NOW }}
              y={{ unit: 'min:s', format: (v) => formatLapTime(v, 1), formatValue: (v) => formatLapTime(v) }}
              series={[
                { id: 'me', name: 'Moi', tone: 'main', points: myAverageLap },
                { id: 'winner', name: 'Vainqueur', tone: 'blue', points: winnerAverageLap },
              ]}
              pointMeaning="1 point = 1 course"
            />
          </Card>
          <Card title="Mes temps au tour" level={3}>
            <Chart
              title="Mes temps au tour"
              hideTitle
              x={{ kind: 'number', label: 'Tour' }}
              y={{ unit: 'min:s', format: (v) => formatLapTime(v, 1), formatValue: (v) => formatLapTime(v) }}
              series={[{ id: 'me', name: 'Moi', points: lapTimes }]}
              xRows={[{ name: 'Vent', icon: 'wind', tone: 'wind', unit: 'km/h', values: [{ x: 2, text: '18', arrow: { deg: 124, strength: 0.45 } }] }]}
              references={[{ y: cleanAverage, label: 'Ma moyenne sur les tours propres' }]}
            />
          </Card>
          <Card title="Sans données" level={3}>
            <Chart
              title="Sans données"
              hideTitle
              x={{ kind: 'time', period, end: NOW }}
              y={{ label: 'iRating', unit: 'points', format: (v) => formatNumber(v), integer: true }}
              series={[{ id: 'me', name: 'Moi', points: [] }]}
              empty="Aucune course sur cette période."
            />
          </Card>
        </Grid>
      </Section>

      <Section title="Tableau" subtitle="DataTable">
        <Card title="Mes courses" level={3} action={opened ? `Course ouverte : ${opened}` : undefined}>
          <DataTable
            caption="Mes dernières courses, la plus récente en haut"
            columns={raceColumns}
            rows={races}
            rowKey={(race) => race.id}
            onRowClick={(race) => setOpened(`${race.track}, ${formatDate(race.date)}`)}
            rowActionLabel={(race) => `Ouvrir la course ${race.track} du ${formatDate(race.date)}`}
          />
        </Card>
      </Section>


      <Section title="Mes courses" subtitle="RaceCard dans RaceCardGrid, Section qui se plie (fold)" fold={{ open: racesOpen, onToggle: () => setRacesOpen(!racesOpen) }}>
        <RaceCardGrid>
          {[races[0], races[2], races[4]].flatMap((race) => (race ? [race] : [])).map((race) => (
            <RaceCard
              key={race.id}
              track={race.track}
              car={race.car}
              when={formatDateTime(race.date)}
              start={race.start}
              finish={race.finish}
              moments={race.moments}
              thumbnail={null}
              bestLap={{ time: formatLapTime(race.bestLap), detail: bestLapDetail(race.gapToBest) }}
              onOpen={() => setOpened(`${race.track}, ${formatDate(race.date)}`)}
            />
          ))}
        </RaceCardGrid>
      </Section>

      <Section title="Mes moments, en grand" subtitle="MomentsFeed : une action à la fois, en boucle, filtres au-dessus (FilterMenu) ; seul sur sa page, il en prend toute la hauteur">
        <FeedExample />
      </Section>

      <Section title="Une course" subtitle="Facts, Weather, VideoPlayer et ses calques : RaceTower, TrackMap, MomentsLayer">
        <Facts label="Ma course" size="lg">
          <Fact icon="flag" name="Départ, arrivée et partants">
            <PositionChange start={8} finish={5} of={15} />
          </Fact>
          <Fact icon="clock" tone="best-lap" name="Mon meilleur tour">
            {formatLapTime(91.842)}
          </Fact>
          <Fact icon={{ shape: <MomentShape kind="mistake" /> }} name="Points d’incident d’iRacing">
            1x
          </Fact>
        </Facts>
        <Weather weather={{ air_c: 18.6, track_c: 20.1, wind_kmh: 18, wind_from_deg: 303.7, rain_pct: 12, sky: 'mostly_cloudy' }} />
        <Inline>
          {(['clear', 'partly_cloudy', 'mostly_cloudy', 'overcast'] as const).map((sky) => (
            <Weather key={sky} weather={{ air_c: null, track_c: null, wind_kmh: null, wind_from_deg: null, rain_pct: null, sky }} />
          ))}
        </Inline>
        <VideoPlayer
          label="Vidéo de la course"
          segments={raceVideo}
          highlights={raceHighlights}
          chapters={raceChapters}
          stops={raceMoments}
          layers={RACE_LAYERS}
          empty="Pas encore de vidéo pour cette course."
        />
        <Grid columns={2}>
          <Card title="Ma position, tour par tour" level={3}>
            <PositionChart title="Ma position, tour par tour" points={positions} currentLap={7} />
          </Card>
          <Card title="Ma place, course par course" level={3}>
            <PlaceGapChart
              title="Ma place, course par course"
              races={[
                { x: 1, finish: 8, pace: 17 },
                { x: 2, finish: 5, pace: 5 },
                { x: 3, finish: 14, pace: 4 },
                { x: 4, finish: 12, pace: null },
              ]}
            />
          </Card>
          <Card
            title="Chronos et places"
            level={3}
            action={
              <Legend
                items={[
                  { label: 'meilleur tour', marker: 'square', tone: 'best-lap' },
                  { label: 'meilleur secteur', marker: 'square', tone: 'best-sector' },
                ]}
              />
            }
          >
            <Inline>
              <LapTimeText value="1:31.842" highlight="best-lap" />
              <LapTimeText value="33.950" highlight="best-sector" />
              <LapTimeText value="1:32.115" />
              <LapTimeText value="1:31.690" muted notClean="sortie de piste" />
              <PlacesText places={1} />
              <PlacesText places={-2} />
            </Inline>
          </Card>
        </Grid>
      </Section>

      <Section title="Mes tours sur une course" subtitle="LapSpread, TrackMap avec virages, Chart avec bandes et repères">
        <Grid columns={2} align="start">
          <Card title="Régularité : mes 10 tours, dont 9 propres" level={3}>
            <LapSpread
              laps={[
                ...cleanLaps.map((lap) => ({ n: lap.x, time: lap.y, best: lap.x === 9 })),
                { n: 16, time: 113.42, clean: false, note: 'tête-à-queue' },
              ]}
              theoretical={91.24}
              format={(v, digits) => formatLapTime(v, digits)}
              axisLabel="Temps au tour (min:s)"
              label="Mes 10 tours, dont 9 propres"
            />
          </Card>
          <Card title="Mes virages face aux pilotes de mon niveau" level={3}>
            <TrackMap
              points={trackPoints}
              corners={[
                { id: 'V1', progress: 0.08, value: formatGap(-0.21), tone: 'gain', description: 'Virage 1 : −0,21 s par tour' },
                { id: 'V2', progress: 0.3, value: formatGap(0.02), tone: 'neutral', description: 'Virage 2 : pareil' },
                { id: 'V3', progress: 0.55, value: formatGap(0.38), tone: 'loss', description: 'Virage 3 : +0,38 s par tour' },
              ]}
              label="Carte des virages"
            />
          </Card>
        </Grid>
        <Card title="Mon chrono face au vainqueur" level={3}>
          <Chart
            title="Mon chrono face au vainqueur"
            hideTitle
            x={{ kind: 'number', label: 'Tour', hideLabel: true }}
            y={{ unit: 'min:s', hideUnit: true, format: (v, step = 1) => formatLapTime(v, step < 1 ? 1 : 0), formatValue: (v) => formatLapTime(v) }}
            series={[
              { id: 'me', name: 'Moi', tone: 'main', points: myLaps },
              { id: 'winner', name: 'Keller', tone: 'reference', points: winnerLaps },
            ]}
            between={['me', 'winner']}
            height={280}
            signs={
              <Legend items={[{ label: 'pression', signs: [{ shape: 'attack', hollow: true }, { shape: 'defense', hollow: true }] }]} label="Légende des signes" />
            }
          />
        </Card>
      </Section>

      <Section title="Mon meilleur tour" subtitle="DrivingMap : un tour seul, puis comparé à un autre">
        <Card title="Mon meilleur tour" level={3}>
          <DrivingMap driving={driving} lap={driving.laps[0]} corners={drivenCorners} label="Ma trajectoire au tour 3" />
        </Card>
        <Card title="Mon meilleur tour face à Keller" level={3}>
          <DrivingMap driving={driving} lap={driving.laps[0]} other={{ lap: driving.laps[1], name: 'Keller' }} corners={drivenCorners} label="Ma trajectoire au tour 3, face à Keller" />
        </Card>
      </Section>

      <Section title="Face à un pilote plus rapide" subtitle="TrackMap aux tronçons colorés (colorZones), CornerDuel">
        <Grid columns={2} wideFirst>
          <Card title="Mes virages face à Keller" level={3}>
            <TrackMap
              points={trackPoints}
              colorZones
              corners={[
                { id: 'V1', progress: 0.08, span: [0, 0.2], value: formatGap(-0.21), tone: 'gain', description: 'Virage 1 : −0,21 s par tour', onSelect: () => undefined },
                { id: 'V2', progress: 0.3, span: [0.2, 0.45], value: formatGap(0.02), tone: 'neutral', description: 'Virage 2 : +0,02 s par tour', onSelect: () => undefined },
                { id: 'V3', progress: 0.55, span: [0.45, 0.7], value: formatGap(0.26), tone: 'loss', selected: true, description: 'Virage 3 : +0,26 s par tour', onSelect: () => undefined },
                { id: 'V4', progress: 0.85, span: [0.7, 1], value: formatGap(0.15), tone: 'loss', description: 'Virage 4 : +0,15 s par tour', onSelect: () => undefined },
              ]}
              label="Carte des virages, écart par tour face à Keller"
            />
          </Card>
          <Card title={<>Nos pilotages <CornerPlace id="V3" name="Shell Oils" /></>} level={3}>
            <Stack>
              <CornerDuel
                corner={{
                  start_pct: 0.45, apex_pct: 0.55, end_pct: 0.7, loss_s: 0.26, entry_loss_s: 0.33, exit_loss_s: -0.07,
                  me: { brake_m: 134, min_speed_kmh: 95, exit_speed_kmh: 161, braking_known: true, phases: { brake_m: 139, turn_in_m: 62, release_m: 34, throttle_m: 20, first_drop_m: -8, full_throttle_m: -46 } },
                  ref: { brake_m: 123, min_speed_kmh: 87, exit_speed_kmh: 161, braking_known: true },
                  speed: { from_m: -160, step_m: 20, my_kmh: [186, 187, 176, 157, 139, 123, 110, 100, 95, 97, 103, 111, 119, 126], ref_kmh: [187, 188, 184, 168, 148, 129, 112, 97, 87, 91, 99, 109, 118, 126] },
                }}
                name="Keller"
                trackM={4000}
                now={0.4}
              />
              {/* Course analysée par une ancienne version : ni courbes ni gestes. Sans vrai freinage, et une vitesse inconnue. */}
              <CornerDuel
                corner={{
                  start_pct: 0.7, apex_pct: 0.85, end_pct: 1, loss_s: 0.15, entry_loss_s: 0.02, exit_loss_s: 0.13,
                  me: { brake_m: null, min_speed_kmh: 168, exit_speed_kmh: 190, braking_known: true, phases: null }, ref: { brake_m: 62, min_speed_kmh: 171, exit_speed_kmh: null, braking_known: true }, speed: null,
                }}
                name="Keller"
                trackM={4000}
              />
              {/* Sans télémétrie : les courbes, pas mes gestes. L'un freine bien plus tard que l'autre. */}
              <CornerDuel
                corner={{
                  start_pct: 0.2, apex_pct: 0.3, end_pct: 0.45, loss_s: 0.41, entry_loss_s: 0.38, exit_loss_s: 0.03,
                  me: { brake_m: 120, min_speed_kmh: 88, exit_speed_kmh: 170, braking_known: true, phases: null }, ref: { brake_m: 20, min_speed_kmh: 131, exit_speed_kmh: 172, braking_known: true },
                  speed: { from_m: -140, step_m: 20, my_kmh: [168, 169, 156, 134, 113, 97, 89, 88, 96, 108, 119, 129], ref_kmh: [169, 171, 172, 173, 173, 172, 166, 131, 133, 139, 146, 152] },
                }}
                name="Keller"
                trackM={4000}
              />
            </Stack>
          </Card>
        </Grid>
      </Section>

      <Section title="La semaine" subtitle="TrackMap avec zones de virages et repères, PassageList, VideoDialog, Chart avec valeurs sur les points">
        <Grid columns={2} wideFirst>
          <Card
            title="Ma semaine sur le circuit"
            level={3}
            action={
              <Legend
                items={[
                  { label: 'je dépasse', marker: 'up', tone: 'gain' },
                  { label: 'je suis dépassé', marker: 'down', tone: 'loss' },
                ]}
                label="Légende de la carte"
              />
            }
          >
            <TrackMap
              points={trackPoints}
              size="large"
              corners={[
                { id: 'V1', progress: 0.08, span: [0, 0.2], value: formatGap(-0.21), tone: 'gain', description: 'Virage 1 : −0,21 s par passage', onSelect: () => undefined },
                { id: 'V2', progress: 0.3, span: [0.2, 0.45], value: formatGap(0.02), tone: 'neutral', description: 'Virage 2 : pareil', onSelect: () => undefined },
                { id: 'V3', progress: 0.55, span: [0.45, 0.7], value: formatGap(0.38), tone: 'loss', selected: true, description: 'Virage 3 : +0,38 s par passage', onSelect: () => undefined },
                { id: 'V4', progress: 0.85, span: [0.7, 1], value: formatGap(-0.05), tone: 'gain', description: 'Virage 4 : −0,05 s par passage', onSelect: () => undefined },
              ]}
              marks={[
                { id: 'a', x: trackPoints[10]?.[1] ?? 0, y: trackPoints[10]?.[2] ?? 0, shape: 'up', tone: 'gain', description: 'Je dépasse Keller, tour 6', onSelect: () => undefined },
                { id: 'b', x: trackPoints[60]?.[1] ?? 0, y: trackPoints[60]?.[2] ?? 0, shape: 'down', tone: 'loss', description: 'Novak me dépasse, tour 1', onSelect: () => undefined },
              ]}
              label="Carte du circuit : mes virages et mes dépassements de la semaine"
            />
          </Card>
          <Card title={<>Mes passages <CornerPlace id="V3" name="Shell Oils" />, du meilleur au pire</>} level={3}>
            <PassageList
              label="Mes passages à Shell Oils"
              rows={[
                { id: '1', label: 'ven. 18 déc., 21 h 40, tour 10', lost: 0, onPlay: () => undefined },
                { id: '2', label: 'ven. 18 déc., 19 h 00, tour 7', lost: 0.05, onPlay: () => undefined },
                { id: '3', label: 'mer. 16 déc., 21 h 40, tour 3', lost: 0.11, onPlay: () => undefined },
                { id: '4', label: 'mar. 15 déc., 21 h 40, tour 9', lost: 0.24 },
                { id: '5', label: 'mar. 15 déc., 21 h 40, tour 4', lost: 0.45, onPlay: () => undefined },
              ]}
            />
            <Inline>
              <Button onClick={() => setDialog(true)}>Ouvrir le lecteur par-dessus la page</Button>
            </Inline>
          </Card>
        </Grid>
        <Card title="Mes chronos, course par course" level={3}>
          <Chart
            title="Mes chronos, course par course"
            hideTitle
            x={{ kind: 'number', label: 'Course', integer: true }}
            y={{ unit: 'min:s', format: (v) => formatLapTime(v, 1), formatPoint: (v) => formatLapTime(v, 2), tickCount: 3 }}
            series={[
              { id: 'best', name: 'Meilleur tour', tone: 'main', points: [92.25, 92.01, 92.1, 91.84].map((y, i) => ({ x: i + 1, y })) },
              { id: 'mean', name: 'Tour moyen', tone: 'blue', points: [92.71, 92.55, 92.62, 92.3].map((y, i) => ({ x: i + 1, y })) },
            ]}
            pointMeaning="1 point = 1 course"
            showValues
            height={200}
          />
        </Card>
        {dialog && (
          <VideoDialog
            title="Je dépasse Keller, tour 6"
            subtitle="mer. 16 déc., 21 h 40"
            segments={[{ src: '/catalogue-clip.webm', videoStart: 0, from: 0, to: 10 }]}
            onClose={() => setDialog(false)}
          />
        )}
      </Section>

      <Section title="Avancement et états" subtitle="ProgressBar, EmptyState, Button, Checkbox, ConfirmDialog">
        <Grid columns={2}>
          <Card title="Analyse en cours" level={3}>
            <ProgressBar label="Course Oulton Park de 21 h 10" detail="prête dans 6 min" value={0.62} />
            <ProgressBar label="Course Spa-Francorchamps de 22 h 05" detail="durée pas encore connue" />
          </Card>
          <Card title="Boutons" level={3}>
            <Inline>
              <Button variant="primary" onClick={() => undefined}>
                Analyser mes courses
              </Button>
              <Button onClick={() => undefined}>Voir la course</Button>
              <Button onClick={() => undefined} disabled>
                Indisponible
              </Button>
              <Checkbox label="Éteindre le PC à la fin" checked={shutdown} onChange={setShutdown} />
              <Button onClick={() => setConfirming(true)}>Fenêtre de confirmation</Button>
              {confirming && (
                <ConfirmDialog title="Analyser cette course" confirmLabel="Analyser" option="Éteindre le PC à la fin" onCancel={() => setConfirming(false)} onConfirm={() => setConfirming(false)}>
                  L’analyse démarre tout de suite.
                </ConfirmDialog>
              )}
              <Button onClick={() => setConfirmingPlain(true)}>Confirmation sans choix</Button>
              {confirmingPlain && (
                <ConfirmDialog title="Arrêter l’analyse" confirmLabel="Arrêter" onCancel={() => setConfirmingPlain(false)} onConfirm={() => setConfirmingPlain(false)}>
                  L’étape en cours s’arrête proprement.
                </ConfirmDialog>
              )}
              <Button onClick={() => setConfirmingChallenge(true)}>Confirmation avec question</Button>
              {confirmingChallenge && (
                <ConfirmDialog
                  title="Supprimer toutes les données"
                  confirmLabel="Tout supprimer"
                  challenge={{ question: RESET_QUESTION, accepts: isResetAnswer }}
                  onCancel={() => setConfirmingChallenge(false)}
                  onConfirm={() => setConfirmingChallenge(false)}
                
/>
              )}
            </Inline>
          </Card>
        </Grid>
        <EmptyState title="Aucune course analysée pour l’instant.">
          Tes courses apparaîtront ici après la prochaine analyse.
        </EmptyState>
      </Section>

      <Section title="Page web privée" subtitle="PcGate, à la place de l’image quand la vidéo est sur le PC ; SignIn ; PhoneFilters, sur téléphone">
        <Grid columns={3}>
          <Card title="PC éteint" level={3}>
            <PcGate status={{ state: 'off', relayOnline: true, etaS: null }} onWake={() => undefined} />
          </Card>
          <Card title="PC qui s’allume" level={3}>
            <PcGate status={{ state: 'waking', relayOnline: true, etaS: 45 }} onWake={() => undefined} />
          </Card>
          <Card title="PC resté éteint" level={3}>
            <PcGate status={{ state: 'failed', relayOnline: true, etaS: null }} onWake={() => undefined} />
          </Card>
        </Grid>
        <Grid columns={2}>
          <Card title="Connexion" level={3}>
            <SignIn name="Rétro iRacing" onSubmit={() => Promise.resolve('Mauvais mot de passe.')} focus={false} />
          </Card>
          <Card title="Filtres sur téléphone" level={3}>
            <PhoneFilters
              marks={[
                { id: 'overtake', label: 'Dépassements', shape: 'overtake' },
                { id: 'battle', label: 'Batailles', shape: 'battle' },
              ]}
              value={phoneMark}
              onChange={setPhoneMark}
              star={<StarToggle label="Mes favoris seulement" on={false} onChange={() => undefined} count={5} />}
              chosen
            >
              <FilterMenu label="Semaine" options={WEEKS} value={ALL} onChange={() => undefined} />
            </PhoneFilters>
          </Card>
        </Grid>
      </Section>

      <Section title="Version de l’appli" subtitle="AppVersion, à droite de la barre du haut (aside d’AppShell)">
        <Grid columns={3}>
          <Card title="À jour" level={3}>
            <AppVersion version="0.1.57" onUpdate={() => undefined} />
          </Card>
          <Card title="Téléchargement" level={3}>
            <AppVersion version="0.1.57" downloading={{ next: '0.1.58', percent: 42 }} onUpdate={() => undefined} />
          </Card>
          <Card title="Échec" level={3}>
            <AppVersion version="0.1.57" failed onUpdate={() => undefined} />
          </Card>
          <Card title="Mise à jour prête" level={3}>
            <AppVersion version="0.1.57" next="0.1.58" onUpdate={() => undefined} />
          </Card>
          <Card title="Pendant une analyse" level={3}>
            <AppVersion version="0.1.57" next="0.1.58" blocked="analysis" onUpdate={() => undefined} />
          </Card>
        </Grid>
      </Section>
    </AppShell>
  );
}

// Deux actions d'exemple sans fichier vidéo : l'image reste noire, le défilement et l'habillage se voient.
const FEED_ITEMS: readonly FeedItem[] = [
  {
    id: 'a',
    kind: 'overtake',
    name: 'Keller',
    sentence: 'Je dépasse Keller, P6 à P5',
    places: { before: 6, after: 5 },
    track: 'Oulton Park',
    corner: 'Druids',
    highlight: { icon: 'battle', text: '3 tours', sentence: '3 tours de bataille' },
    clip: { src: 'about:blank', from: 0, to: 12 },
    favorite: true,
  },
  {
    id: 'b',
    kind: 'battle',
    name: 'Lindqvist',
    sentence: 'Bataille avec Lindqvist',
    places: null,
    track: 'Oulton Park',
    corner: '4',
    highlight: { icon: 'side-by-side', text: '6\u00a0s', sentence: 'Côte à côte pendant 6\u00a0s' },
    clip: { src: 'about:blank', from: 0, to: 12 },
    favorite: false,
  },
];

function FeedExample() {
  const [index, setIndex] = useState(0);
  const [week, setWeek] = useState<string>(ALL);
  const [stars, setStars] = useState<ReadonlySet<string>>(new Set(['a']));
  return (
    <MomentsFeed
      framed
      items={FEED_ITEMS.map((item) => ({ ...item, favorite: stars.has(item.id) }))}
      index={index}
      onIndex={setIndex}
      onFavorite={(id, on) => setStars((previous) => new Set(on ? [...previous, id] : [...previous].filter((s) => s !== id)))}
      filters={
        <FilterMenu label="Semaine" options={WEEKS} value={week} onChange={setWeek} />
      }
    />
  );
}
