// Mon meilleur tour vu de près : ma trajectoire sur la piste, ce que je fais des pédales, mes rapports, mes techniques au
// survol. « Comparer » pose dessous un autre tour de la course, lu dans le replay. Un clic devant un virage lance la vidéo, moi à
// gauche et le plus rapide à droite. L'écran montre, il ne dit jamais quoi faire.
import { useMemo, useState } from 'react';
import { Card, DrivingMap, FilterMenu, LapVideos, type LapToWatch, type WatchedPlace } from '@/components';
import type { RaceViewDoc } from '@/formats/generated';
import type { Driving } from '@/lib/drivenLap';
import { mediaUrl } from '@/lib/api';
import { formatLapTime } from '@/lib/format';
import { raceSegments } from '@/lib/racePlayer';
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
  const [watched, setWatched] = useState<WatchedPlace | null>(null);
  const lap = driving.laps[0];
  /** Moi, puis le meilleur tour des autres, quel que soit celui que je compare sur la carte. */
  const filmed = useMemo((): readonly [LapToWatch, ...LapToWatch[]] | null => {
    if (!lap) return null;
    const [fastest] = others.filter((other) => !other.lap.me).sort((a, b) => a.lap.time_s - b.lap.time_s);
    // Tiré du même replay que la course : s'il s'y est figé, ce film saute aussi.
    const jumps = race.videos.time_jumps?.map(({ from_s, to_s }) => ({ from: from_s, to: to_s }));
    const filmOf = ({ video }: typeof lap) => (video ? [{ src: mediaUrl(video.path), videoStart: video.start_s, from: video.start_s, to: video.end_s, ...(jumps && { jumps }) }] : []);
    // Le mien est aussi filmé à part, par la même caméra que le leur ; à défaut, la course entière.
    const ownFilm = filmOf(lap);
    const inTheRace = raceSegments(race, mediaUrl).filter(({ src, from, to }) => src !== null && to > lap.start_s && from < lap.start_s + lap.time_s);
    const mine = { lap, name: 'Moi', films: ownFilm.length > 0 ? ownFilm : inTheRace };
    const all = fastest ? ([mine, { lap: fastest.lap, name: fastest.name, films: filmOf(fastest.lap) }] as const) : ([mine] as const);
    return all.some(({ films }) => films.length > 0) ? all : null;
  }, [race, lap, others]);
  if (!lap) return null;
  return (
    <Card
      title="Mon meilleur tour"
      info={`Ma trajectoire. La couleur : ce que je fais des pédales ; plus le trait est épais, plus j’appuie. La bulle : le rapport que j’engage à cet endroit.${driving.photo ? '' : ' En gris : là où je roule d’habitude.'} Mes techniques au survol. Un clic sur un virage s’en approche${filmed ? `, un autre lance la vidéo de cet endroit${filmed.length > 1 ? ' : moi à gauche, le meilleur tour des autres à droite' : ''}` : ''}. Comparer : un autre tour passe sous le mien, plus large et plus sombre, et les deux se déroulent en bas, calés sur le même endroit de la piste. Mon écart de temps avec lui : en haut sur ce que montre la carte, près de chaque nom dans ce virage, ligne droite suivante comprise. Rouge : je perds du temps ; vert : j’en gagne.${lap.data === 'any_car' ? ' Cette course n’a pas de télémétrie : mon tour est lu comme celui des autres pilotes.' : ''}`}
      action={others.length > 0 && <FilterMenu label="Comparer" options={others.map(({ id, name, lap }) => ({ id, label: name, detail: formatLapTime(lap.time_s) }))} value={against} onChange={setAgainst} />}
    >
      <DrivingMap driving={driving} lap={lap} other={others.find(({ id }) => id === against)} corners={corners} onWatch={filmed ? setWatched : undefined} label={`Ma trajectoire au tour ${lap.lap}`} />
      {watched && filmed && <LapVideos driving={driving} laps={filmed} {...watched} onClose={() => setWatched(null)} />}
    </Card>
  );
}
