// Météo d'une course : le vent (une flèche qui montre où il va, le nord en haut comme sur la carte),
// les températures, et la pluie seulement quand il y en a.
import { formatWindFrom, formatTemperature, formatWindSpeed } from '@/lib/format';
import styles from './Weather.module.css';

export interface WeatherValues {
  air_c: number | null;
  track_c: number | null;
  wind_kmh: number | null;
  wind_from_deg: number | null;
  rain_pct: number | null;
}

/** Le vent sur une ligne : la flèche, la vitesse et d'où il vient (« 18 km/h du nord-ouest »). */
export function Wind({ kmh, fromDeg }: { kmh: number | null; fromDeg: number | null }) {
  return (
    <span className={styles.wind}>
      {fromDeg !== null && (
        <svg className={styles.arrow} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          {/* Dessinée vers le nord, tournée vers là où va le vent. */}
          <path transform={`rotate(${(fromDeg + 180) % 360} 12 12)`} d="M12 21V4M6 10l6-6 6 6" />
        </svg>
      )}
      {formatWindSpeed(kmh)}
      {fromDeg !== null && ` ${formatWindFrom(fromDeg)}`}
    </span>
  );
}

/** La météo sous les yeux, près de la carte : le vent sur une boussole (nord en haut), puis les températures. */
export function Weather({ weather }: { weather: WeatherValues }) {
  const temperatures = [
    weather.track_c !== null ? `piste ${formatTemperature(weather.track_c)}` : null,
    weather.air_c !== null ? `air ${formatTemperature(weather.air_c)}` : null,
  ].filter(Boolean);
  return (
    <div className={styles.weather}>
      {weather.wind_from_deg !== null && (
        <svg className={styles.compass} viewBox="0 0 48 48" aria-hidden="true" focusable="false">
          <circle cx="24" cy="24" r="22" />
          <text x="24" y="13">
            N
          </text>
          {/* Flèche pleine dessinée vers le nord, tournée vers là où va le vent. */}
          <path transform={`rotate(${(weather.wind_from_deg + 180) % 360} 24 26)`} d="M24 16l8 11h-5v9h-6v-9h-5z" />
        </svg>
      )}
      <div className={styles.values}>
        {weather.wind_kmh !== null && (
          <span>
            Vent {formatWindSpeed(weather.wind_kmh)}
            {weather.wind_from_deg !== null && ` ${formatWindFrom(weather.wind_from_deg)}`}
          </span>
        )}
        {temperatures.length > 0 && <span>En moyenne : {temperatures.join(', ')}</span>}
        {weather.rain_pct !== null && weather.rain_pct > 0 && <span>{`Pluie ${Math.round(weather.rain_pct)}\u00a0%`}</span>}
      </div>
    </div>
  );
}
