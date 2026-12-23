// Le lecteur de « Une course » : la vidéo, et posés dessus le classement autour de moi, la carte du circuit et mes
// moments avec ma place. Chaque calque suit la vidéo de lui-même : la page ne se redessine pas pendant la lecture.
import { useMemo } from 'react';
import { MomentsLayer, RaceTower, TrackMap, VideoPlayer, type PlayerLayer } from '@/components';
import type { RaceViewDoc } from '@/formats/generated';
import { mediaUrl } from '@/lib/api';
import { formatPosition } from '@/lib/format';
import { usePlayerTime } from '@/lib/player/playerContext';
import type { VideoSeek } from '@/lib/player/usePlayback';
import { raceCarsAt, raceChapters, raceHighlights, raceMoments, racePlaceAt, racePlaces, raceSegments } from '@/lib/racePlayer';

export function RacePlayer({ race, seek }: { race: RaceViewDoc; /** Un tour à revoir, choisi hors du lecteur. */ seek: VideoSeek | null }) {
  const { segments, highlights, chapters, moments, layers } = useMemo(() => {
    const bandMoments = raceMoments(race.moments, race.laps);
    const all: PlayerLayer[] = [
      { id: 'standing', label: 'Classement', place: 'corner', content: <StandingLayer race={race} /> },
      ...(race.map ? [{ id: 'map', label: 'Carte', place: 'side', content: <MapLayer race={race} map={race.map} /> } as const] : []),
      { id: 'moments', label: 'Mes moments', place: 'bottom', content: <MomentsLayer moments={bandMoments} places={racePlaces(race)} /> },
    ];
    const video = raceSegments(race, mediaUrl);
    return { segments: video, highlights: raceHighlights(race, video), chapters: raceChapters(race.laps), moments: bandMoments, layers: all };
  }, [race]);
  return (
    <VideoPlayer
      label="Vidéo de la course"
      segments={segments}
      highlights={highlights}
      chapters={chapters}
      stops={moments}
      layers={layers}
      seek={seek}
      empty="Pas encore de vidéo pour cette course."
    />
  );
}

function StandingLayer({ race }: { race: RaceViewDoc }) {
  const { now } = usePlayerTime();
  const { me, ahead, behind, lap } = racePlaceAt(race, now ?? 0);
  return (
    <RaceTower
      me={me === null ? null : { position: me, name: 'Moi' }}
      ahead={ahead}
      behind={behind}
      lap={lap === null ? null : { n: lap, total: race.laps_total ?? race.laps.length }}
    />
  );
}

function MapLayer({ race, map }: { race: RaceViewDoc; map: NonNullable<RaceViewDoc['map']> }) {
  const { now } = usePlayerTime();
  const place = racePlaceAt(race, now ?? 0).me;
  return (
    <TrackMap
      size="overlay"
      points={map.points}
      sectors={map.sectors}
      cars={raceCarsAt(race, now ?? 0)}
      {...(race.weather?.wind_from_deg != null ? { windFromDeg: race.weather.wind_from_deg } : {})}
      label={`Carte du circuit${place !== null ? `, ma voiture en ${formatPosition(place)}` : ''}`}
    />
  );
}
