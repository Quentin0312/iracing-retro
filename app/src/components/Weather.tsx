// Météo d'une course, une icône et une valeur par donnée : le vent (sa direction se lit sur la carte du
// circuit, voir TrackMap), la piste, l'air, et la pluie seulement quand il y en a.
import type { ReactNode } from 'react';
import { formatPercent, formatTemperature, formatTemperatureRange, formatWindSpeed, formatWindTo } from '@/lib/format';
import { Icon } from './Icon';
import styles from './Weather.module.css';

export interface WeatherValues {
  air_c: number | null;
  track_c: number | null;
  wind_kmh: number | null;
  wind_from_deg: number | null;
  rain_pct: number | null;
}

/** Une donnée : le nom n'est écrit nulle part, il se lit au survol. */
function Value({ icon, name, detail, children }: { icon: 'wind' | 'track' | 'air' | 'rain'; name: string; detail?: string; children: ReactNode }) {
  return (
    <li data-kind={icon} title={detail ?? name}>
      <span className={styles.icon} role="img" aria-label={name}>
        <Icon name={icon} size={20} />
      </span>
      {children}
    </li>
  );
}

export function Weather({ weather }: { weather: WeatherValues }) {
  const { wind_kmh: wind, wind_from_deg: from, track_c: track, air_c: air, rain_pct: rain } = weather;
  const windName = from !== null ? `Vent ${formatWindTo(from)}` : 'Vent';
  return (
    <ul className={styles.weather} aria-label="Météo de la course">
      {wind !== null && (
        <Value icon="wind" name={windName}>
          {formatWindSpeed(wind)}
        </Value>
      )}
      {track !== null && (
        <Value icon="track" name="Piste" detail="Piste, moyenne de la course">
          {formatTemperature(track)}
        </Value>
      )}
      {air !== null && (
        <Value icon="air" name="Air" detail="Air, moyenne de la course">
          {formatTemperature(air)}
        </Value>
      )}
      {rain !== null && rain > 0 && (
        <Value icon="rain" name="Pluie">
          {formatPercent(rain / 100)}
        </Value>
      )}
    </ul>
  );
}

/** Les températures de plusieurs courses, de la plus froide à la plus chaude (« 19–21° »). */
export function Temperatures({ weathers }: { weathers: readonly WeatherValues[] }) {
  const track = weathers.flatMap((w) => (w.track_c !== null ? [w.track_c] : []));
  const air = weathers.flatMap((w) => (w.air_c !== null ? [w.air_c] : []));
  if (track.length === 0 && air.length === 0) return null;
  return (
    <ul className={styles.weather} aria-label="Températures des courses">
      {track.length > 0 && (
        <Value icon="track" name="Piste">
          {formatTemperatureRange(track)}
        </Value>
      )}
      {air.length > 0 && (
        <Value icon="air" name="Air">
          {formatTemperatureRange(air)}
        </Value>
      )}
    </ul>
  );
}
