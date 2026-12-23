// Mes tours, à la demande depuis l'en-tête de la course : chronos, secteurs, places et moments de chaque tour. Un
// clic sur un tour le lance dans le lecteur.
import { DataTable, Dialog, LapTimeText, MomentMarks, PlacesText, type Column } from '@/components';
import type { RaceViewDoc } from '@/formats/generated';
import { mediaUrl } from '@/lib/api';
import { formatLapTime, formatNumber, formatSectorTime } from '@/lib/format';
import { happensInLap, momentKind, standaloneMoments, type RaceLap } from '@/lib/race';
import { notCleanReason } from '@/lib/raceLaps';
import { lapShown, raceMoments, raceSegments } from '@/lib/racePlayer';

export function LapsDialog({ race, onPlay, onClose }: { race: RaceViewDoc; onPlay: (lap: RaceLap) => void; onClose: () => void }) {
  const { laps } = race;
  const sectorCount = Math.max(0, ...laps.map((l) => l.sectors_s.length));
  const segments = raceSegments(race, mediaUrl);
  const named = new Map(raceMoments(race.moments, laps).map((m) => [m.id, m]));
  const momentsOf = (lap: RaceLap) =>
    standaloneMoments(race.moments)
      .filter((m) => momentKind(m) !== 'battle' && happensInLap(lap, m))
      .flatMap((m) => named.get(m.id) ?? [])
      // Dans l'ordre où je les vis ; le départ dure, mais il vient avant les dépassements qu'il contient.
      .sort((a, b) => Number(b.kind === 'start') - Number(a.kind === 'start') || a.at - b.at)
      .map(({ id, kind, title }) => ({ id, kind, label: title }));
  const columns: Column<RaceLap>[] = [
    { id: 'n', header: 'Tour', numeric: true, cell: (lap) => formatNumber(lap.n) },
    {
      id: 'time',
      header: 'Temps',
      numeric: true,
      cell: (lap) => (
        <LapTimeText
          value={formatLapTime(lap.time_s)}
          highlight={lap.best ? 'best-lap' : undefined}
          muted={!lap.clean}
          notClean={notCleanReason(lap, race.moments) ?? undefined}
        />
      ),
    },
    ...Array.from({ length: sectorCount }, (_, k): Column<RaceLap> => ({
      id: `s${k + 1}`,
      header: `S${k + 1}`,
      numeric: true,
      cell: (lap) => <LapTimeText value={formatSectorTime(lap.sectors_s[k])} highlight={lap.best_sectors[k] ? 'best-sector' : undefined} muted={!lap.clean} />,
    })),
    {
      id: 'places',
      header: 'Places',
      info: 'Places gagnées ou perdues pendant le tour (au premier tour : par rapport à la grille de départ).',
      numeric: true,
      cell: (lap) => <PlacesText places={lap.places} />,
    },
    { id: 'moments', header: 'Moments', cell: (lap) => <MomentMarks moments={momentsOf(lap)} note={lap.pit ? 'Stand' : undefined} /> },
  ];
  return (
    <Dialog title="Mes tours" onClose={onClose}>
      <DataTable
        caption="Mes tours : chrono, secteurs, places gagnées ou perdues, moments"
        columns={columns}
        rows={laps}
        rowKey={(lap) => String(lap.n)}
        onRowClick={onPlay}
        canClickRow={(lap) => lapShown(lap, segments)}
        rowActionLabel={(lap) => `Voir le tour ${lap.n}`}
      />
    </Dialog>
  );
}
