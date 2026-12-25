// Moi face à un pilote plus rapide de ma course : la carte dit où je perds et où je gagne, un virage choisi montre
// nos deux pilotages côte à côte, et la vidéo de mon passage les suit. L'écran montre, il ne dit jamais quoi faire.
import { useMemo, useState } from 'react';
import { Card, CornerDuel, CornerPlace, Grid, Stack, TrackMap, VideoDialog, VideoThumbButton, type PlayerLayer } from '@/components';
import type { RaceViewDoc } from '@/formats/generated';
import { mediaUrl } from '@/lib/api';
import { atCorner, cornerHeading } from '@/lib/corners';
import { costliest, duelPosition, duelVideo, type DuelCorner, type RaceReference } from '@/lib/duel';
import { formatGap, formatSeconds } from '@/lib/format';
import { usePlayerTime } from '@/lib/player/playerContext';
import { carProgressAt } from '@/lib/race';
import { cornerTone, SAME_GAP_S } from '@/lib/raceLaps';
import { raceSegments } from '@/lib/racePlayer';

export function FasterDriver({ race, reference, map, trackM }: { race: RaceViewDoc; reference: RaceReference; map: NonNullable<RaceViewDoc['map']>; trackM: number }) {
  const name = reference.name ?? 'Pilote inconnu';
  const [chosen, setChosen] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const corner = reference.corners.find((c) => c.id === chosen) ?? costliest(reference.corners);
  const video = useMemo(() => (corner ? duelVideo(race, corner, raceSegments(race, mediaUrl)) : null), [race, corner]);
  const corners = reference.corners.map((c) => ({
    id: c.id,
    progress: c.apex_pct,
    span: [c.start_pct, c.end_pct] as const,
    value: formatGap(c.loss_s),
    tone: cornerTone(c.loss_s),
    selected: c.id === corner?.id,
    description: `${cornerHeading(c.id, c.name)} : ${formatGap(c.loss_s)} par tour face à ${name}`,
    onSelect: () => setChosen(c.id),
  }));
  const layers = useMemo((): PlayerLayer[] => (corner ? [{ id: 'duel', label: 'Nos pilotages', place: 'bottom', content: <DuelLayer race={race} corner={corner} name={name} trackM={trackM} /> }] : []), [race, corner, name, trackM]);

  return (
    <Grid columns={2}>
      <Card
        title={`Mes virages face à ${name}`}
        level={3}
        info={`Le pilote de ma course, sur la même voiture, le plus proche de 1 s plus rapide que moi : ${formatGap(reference.gap_s)} entre nos meilleurs tours propres. Par virage : mon temps habituel moins le sien, passages propres seulement, ligne droite suivante comprise. Rouge : je suis plus lent ; vert : plus rapide ; gris : moins de ${formatSeconds(SAME_GAP_S)} d’écart. Un clic sur un virage montre nos deux pilotages.`}
      >
        <TrackMap points={map.points} corners={corners} colorZones size="large" label={`Carte des virages, écart par tour face à ${name}`} />
      </Card>
      {corner && (
        <Card
          title={
            <>
              Nos pilotages <CornerPlace id={corner.id} name={corner.name} />
            </>
          }
          level={3}
          info="D’habitude, sur nos passages propres. Courbes : nos vitesses au même endroit de la piste, la plus basse écrite ; moins de 4 km/h d’écart ne compte pas, la trajectoire la fausse un peu. Barres : début du freinage, en mètres avant le point le plus lent. Avec ma télémétrie : freinage, trail braking (je tourne en relâchant le frein), reprise de l’accélérateur jusqu’à la pleine charge ; une marche dans la reprise : je relâche. Les gestes de l’autre pilote ne sont pas mesurables. Dessous : mon écart à l’entrée, puis à la sortie."
        >
          <Stack>
            <CornerDuel corner={corner} name={name} trackM={trackM} />
            {video && <VideoThumbButton thumbnail={video.thumbnail} badge="Ma vidéo" label={`Voir mon passage ${atCorner(corner.id, corner.name)}`} onPlay={() => setPlaying(true)} />}
          </Stack>
        </Card>
      )}
      {playing && corner && video && (
        <VideoDialog
          title={`Mon passage ${atCorner(corner.id, corner.name)}`}
          subtitle={`Tour ${reference.my_lap}`}
          segments={video.segments}
          layers={layers}
          onClose={() => setPlaying(false)}
        />
      )}
    </Grid>
  );
}

/** Nos deux pilotages sur la vidéo, avec ma place dans le virage à l'instant montré. */
function DuelLayer({ race, corner, name, trackM }: { race: RaceViewDoc; corner: DuelCorner; name: string; trackM: number }) {
  const { now } = usePlayerTime();
  const progress = now === null ? null : carProgressAt(race.timeline, String(race.me), now);
  return <CornerDuel corner={corner} name={name} trackM={trackM} overlay now={progress === null ? null : duelPosition(corner, trackM, progress)} />;
}
