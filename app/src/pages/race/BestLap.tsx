// Mon meilleur tour vu de près : ma trajectoire sur la piste, ce que je fais des pédales, mes rapports, mes techniques au
// survol. « Comparer » pose dessous un autre tour de la course, lu dans le replay. L'écran montre, il ne dit jamais quoi faire.
import { useMemo, useState } from 'react';
import { Card, DrivingMap, FilterMenu } from '@/components';
import type { RaceViewDoc } from '@/formats/generated';
import type { Driving } from '@/lib/drivenLap';
import { formatLapTime, formatSeconds } from '@/lib/format';
import { SAME_GAP_S } from '@/lib/raceLaps';
import { ALL } from '@/lib/races';

export function BestLap({ race, driving }: { race: RaceViewDoc; driving: Driving }) {
  const [against, setAgainst] = useState(ALL);
  const corners = useMemo(() => race.corners.flatMap(({ id, name, apex_pct, start_pct, end_pct }) => (apex_pct == null ? [] : [{ id, name, progress: apex_pct, span: start_pct == null || end_pct == null ? undefined : ([start_pct, end_pct] as const) }])), [race.corners]);
  const others = useMemo(
    () =>
      driving.laps.slice(1).map((lap, i) => ({
        id: String(i),
        lap,
        name: lap.me ? 'Moi, sans mes données' : (race.drivers[lap.car_idx] ?? 'Pilote inconnu'),
      })),
    [driving.laps, race.drivers],
  );
  const lap = driving.laps[0];
  if (!lap) return null;
  return (
    <Card
      title="Mon meilleur tour"
      info={`Ma trajectoire. La couleur : ce que je fais des pédales ; plus le trait est épais, plus j’appuie. La bulle : le rapport que j’engage à cet endroit.${driving.photo ? '' : ' En gris : là où je roule d’habitude.'} Mes techniques au survol. Un clic sur un virage s’en approche, un autre s’approche encore. Comparer : un autre tour passe sous le mien, plus large et plus sombre, et les deux se déroulent en bas, calés sur le même endroit de la piste. Mon écart de temps : en haut sur ce que montre la carte, près de chaque nom dans ce virage, ligne droite suivante comprise ; gris : moins de ${formatSeconds(SAME_GAP_S)}.${lap.data === 'any_car' ? ' Cette course n’a pas de télémétrie : mon tour est lu comme celui des autres pilotes.' : ''}`}
      action={others.length > 0 && <FilterMenu label="Comparer" options={others.map(({ id, name, lap }) => ({ id, label: name, detail: formatLapTime(lap.time_s) }))} value={against} onChange={setAgainst} />}
    >
      <DrivingMap driving={driving} lap={lap} other={others.find(({ id }) => id === against)} corners={corners} label={`Ma trajectoire au tour ${lap.lap}`} />
    </Card>
  );
}
