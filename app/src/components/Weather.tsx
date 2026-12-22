// Météo d'une course, en logos et en couleurs : le vent sur une boussole (nord en haut comme sur la
// carte, la flèche montre où il va), la piste, l'air, et la pluie seulement quand il y en a.
import { formatPercent, formatTemperature, formatWindSpeed, formatWindTo } from '@/lib/format';
import { Icon } from './Icon';
import styles from './Weather.module.css';

export interface WeatherValues {
  air_c: number | null;
  track_c: number | null;
  wind_kmh: number | null;
  wind_from_deg: number | null;
  rain_pct: number | null;
}

export function Weather({ weather }: { weather: WeatherValues }) {
  const { wind_kmh: wind, wind_from_deg: from, track_c: track, air_c: air, rain_pct: rain } = weather;
  return (
    <div className={styles.weather}>
      {wind !== null && from !== null && (
        <svg className={styles.compass} viewBox="0 0 48 48" aria-hidden="true" focusable="false">
          <title>{`Vent ${formatWindTo(from)}, le nord en haut`}</title>
          <circle cx="24" cy="24" r="22" />
          <text x="24" y="12">
            N
          </text>
          {/* Flèche pleine dessinée vers le nord, tournée vers là où va le vent. */}
          <path transform={`rotate(${(from + 180) % 360} 24 26)`} d="M24 15l9 12h-6v10h-6V27h-6z" />
        </svg>
      )}
      <ul className={styles.values} aria-label="Météo de la course">
      {wind !== null && (
        <li data-kind="wind" title={`Vent ${formatWindSpeed(wind)}${from !== null ? ` ${formatWindTo(from)}` : ''}`}>
          <Icon name="wind" size={20} />
          <span className={styles.hidden}>Vent {from !== null ? formatWindTo(from) : ''}</span>
          {formatWindSpeed(wind)}
        </li>
      )}
      {track !== null && (
        <li data-kind="track" title="Piste, moyenne de la course">
          <Icon name="track" size={20} />
          <span className={styles.hidden}>Piste</span>
          {formatTemperature(track)}
        </li>
      )}
      {air !== null && (
        <li data-kind="air" title="Air, moyenne de la course">
          <Icon name="air" size={20} />
          <span className={styles.hidden}>Air</span>
          {formatTemperature(air)}
        </li>
      )}
      {rain !== null && rain > 0 && (
        <li data-kind="rain">
          <Icon name="rain" size={20} />
          <span className={styles.hidden}>Pluie</span>
          {formatPercent(rain / 100)}
        </li>
      )}
      </ul>
    </div>
  );
}
