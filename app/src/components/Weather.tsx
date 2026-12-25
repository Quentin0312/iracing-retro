// Météo d'une course, une icône et une valeur par donnée : le vent (sa direction se lit sur la carte du
// circuit, voir TrackMap), la piste, l'air, et la pluie seulement quand il y en a. Le ciel est son icône, sans mot.
import { formatPercent, formatTemperature, formatWindSpeed, formatWindTo } from '@/lib/format';
import { SKIES, type Sky } from '@/lib/sky';
import { Fact, Facts } from './Facts';

export interface WeatherValues {
  air_c: number | null;
  track_c: number | null;
  wind_kmh: number | null;
  wind_from_deg: number | null;
  rain_pct: number | null;
  sky?: Sky | null;
}

export function Weather({ weather }: { weather: WeatherValues }) {
  const { wind_kmh: wind, wind_from_deg: from, track_c: track, air_c: air, rain_pct: rain, sky } = weather;
  const windName = from !== null ? `Vent ${formatWindTo(from)}` : 'Vent';
  return (
    <Facts label="Météo de la course">
      {sky && <Fact icon={SKIES[sky].icon} name={SKIES[sky].name} />}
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
