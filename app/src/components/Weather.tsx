// Météo d'une course, une icône et une valeur par donnée : le vent (sa direction se lit sur la carte du
// circuit, voir TrackMap), la piste, l'air, et la pluie seulement quand il y en a.
import { formatPercent, formatTemperature, formatTemperatureRange, formatWindSpeed, formatWindTo } from '@/lib/format';
import { Fact, Facts } from './Facts';

export interface WeatherValues {
  air_c: number | null;
  track_c: number | null;
  wind_kmh: number | null;
  wind_from_deg: number | null;
  rain_pct: number | null;
}

export function Weather({ weather }: { weather: WeatherValues }) {
  const { wind_kmh: wind, wind_from_deg: from, track_c: track, air_c: air, rain_pct: rain } = weather;
  const windName = from !== null ? `Vent ${formatWindTo(from)}` : 'Vent';
  return (
    <Facts label="Météo de la course">
      {wind !== null && (
        <Fact icon="wind" tone="wind" name={windName}>
          {formatWindSpeed(wind)}
        </Fact>
      )}
      {track !== null && (
        <Fact icon="track" tone="track" name="Piste" detail="Piste, moyenne de la course">
          {formatTemperature(track)}
        </Fact>
      )}
      {air !== null && (
        <Fact icon="air" tone="air" name="Air" detail="Air, moyenne de la course">
          {formatTemperature(air)}
        </Fact>
      )}
      {rain !== null && rain > 0 && (
        <Fact icon="rain" tone="rain" name="Pluie">
          {formatPercent(rain / 100)}
        </Fact>
      )}
    </Facts>
  );
}

/** Les températures de plusieurs courses, de la plus froide à la plus chaude (« 19–21° »). */
export function Temperatures({ weathers }: { weathers: readonly WeatherValues[] }) {
  const track = weathers.flatMap((w) => (w.track_c !== null ? [w.track_c] : []));
  const air = weathers.flatMap((w) => (w.air_c !== null ? [w.air_c] : []));
  if (track.length === 0 && air.length === 0) return null;
  return (
    <Facts label="Températures des courses">
      {track.length > 0 && (
        <Fact icon="track" tone="track" name="Piste">
          {formatTemperatureRange(track)}
        </Fact>
      )}
      {air.length > 0 && (
        <Fact icon="air" tone="air" name="Air">
          {formatTemperatureRange(air)}
        </Fact>
      )}
    </Facts>
  );
}
