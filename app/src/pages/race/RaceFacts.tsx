// La course en une ligne, en icônes et en valeurs : départ et arrivée, mon meilleur tour, mes tours (un clic les
// ouvre), le niveau du plateau, mes incidents, et la météo à droite.
import { Button, Fact, Facts, Inline, MomentShape, PositionChange, Weather } from '@/components';
import type { RaceViewDoc } from '@/formats/generated';
import { formatLapTime, formatNumber, formatPosition } from '@/lib/format';

export function RaceFacts({ race, onLaps }: { race: RaceViewDoc; onLaps: () => void }) {
  const best = race.laps.find((lap) => lap.best)?.time_s;
  // Mes tours, ceux que la fenêtre montre : pas ceux de la course, quand un arrêt au stand m'en a coûté un.
  const laps = race.laps.length;
  // Une pénalité peut changer la place : celle de la ligne (la courbe) et celle du classement se disent toutes deux.
  const penalised = race.finish_on_track != null && race.finish != null && race.finish_on_track !== race.finish;
  return (
    <Inline spread>
      <Facts label="Ma course" size="lg">
        <Fact
          icon="flag"
          name="Départ, arrivée et partants"
          {...(penalised ? { detail: `Classé ${formatPosition(race.finish)} après pénalité, ${formatPosition(race.finish_on_track)} sur la ligne d’arrivée` } : {})}
        >
          <PositionChange start={race.grid} finish={race.finish} {...(race.starters != null ? { of: race.starters } : {})} />
        </Fact>
        {best != null && (
          <Fact icon="clock" tone="best-lap" name="Mon meilleur tour">
            {formatLapTime(best)}
          </Fact>
        )}
        {race.sof != null && (
          <Fact icon="driver" name="Niveau du plateau (SOF)">
            {formatNumber(race.sof)}
          </Fact>
        )}
        {race.incidents != null && (
          <Fact icon={{ shape: <MomentShape kind="mistake" /> }} name="Points d’incident d’iRacing">
            {`${race.incidents}x`}
          </Fact>
        )}
        <li>
          <Button icon="laps" onClick={onLaps}>{`${formatNumber(laps)} ${laps > 1 ? 'tours' : 'tour'}`}</Button>
        </li>
      </Facts>
      {race.weather && <Weather weather={race.weather} />}
    </Inline>
  );
}
