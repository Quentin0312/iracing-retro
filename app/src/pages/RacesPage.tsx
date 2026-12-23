// Page « Mes courses », validée par Quentin le 20/12 sur la maquette (spec de l'appli, section
// Mes courses) : toutes mes courses, la plus récente en haut, une carte par course, groupées par saison et
// semaine de course d'iRacing ; un clic sur une semaine la plie (demande de Quentin du 22/12). Filtres circuit,
// voiture, série, catégorie et semaine en haut à droite. Un clic sur une carte ouvre la course.
import { useMemo, useState } from 'react';
import { EmptyState, GapText, FilterMenu, PageHeader, RaceCard, RaceCardGrid, Section, Stack } from '@/components';
import { mediaUrl, useRaces } from '@/lib/api';
import { formatDateTime, formatLapTime } from '@/lib/format';
import { ALL, carName, categoryName, filterChoices, filterRaces, seriesName, trackName, type RaceEntry } from '@/lib/races';
import { groupBySeasonWeek, seasonWeekDate, seasonWeekLabel, seasonWeekOptions, useFoldedWeeks } from '@/lib/seasonWeek';

const GAP_INFO = 'Mon meilleur tour comparé au meilleur tour de la course, pilotes de ma classe (tours propres).';

/** Image de la carte : la vignette de l'index, sinon (index d'avant la 1.2) la course entière, brute. */
function thumbnailOf(race: RaceEntry): { src: string; at: number } | null {
  if (race.vignette) return { src: mediaUrl(race.vignette.fichier), at: race.vignette.instant_s };
  return race.course_entiere ? { src: mediaUrl(race.course_entiere), at: 300 } : null;
}

export interface RacesPageProps {
  onOpenRace: (id: string) => void;
}

export function RacesPage({ onOpenRace }: RacesPageProps) {
  const races = useRaces();
  const [track, setTrack] = useState<string>(ALL);
  const [car, setCar] = useState<string>(ALL);
  const [category, setCategory] = useState<string>(ALL);
  const [series, setSeries] = useState<string>(ALL);
  const [week, setWeek] = useState<string>(ALL);
  const [folded, setFolded] = useFoldedWeeks();

  const all = useMemo(() => (races.status === 'ready' ? races.data.courses : []), [races]);
  const groups = useMemo(() => groupBySeasonWeek(filterRaces(all, { track, car, category, series, week }), (race) => race.season_week), [all, track, car, category, series, week]);

  if (races.status === 'error') {
    return (
      <>
        <PageHeader title="Mes courses" />
        {races.kind === 'offline' ? (
          <EmptyState title="L’appli ne trouve pas ses données.">
            Le serveur des données ne répond pas : le lancer avec python -m iretro.server.
          </EmptyState>
        ) : (
          <EmptyState title="La liste de mes courses ne se lit pas." />
        )}
      </>
    );
  }
  if (races.status === 'loading') {
    return (
      <>
        <PageHeader title="Mes courses" />
        <EmptyState title="Chargement de mes courses…" />
      </>
    );
  }
  if (all.length === 0) {
    return (
      <>
        <PageHeader title="Mes courses" />
        <EmptyState title="Aucune course analysée pour l’instant." />
      </>
    );
  }

  return (
    <Stack>
      <PageHeader
        title="Mes courses"
        filters={
          <>
            <FilterMenu label="Circuit" options={filterChoices(all.map(trackName))} value={track} onChange={setTrack} />
            <FilterMenu label="Voiture" options={filterChoices(all.map(carName))} value={car} onChange={setCar} />
            <FilterMenu label="Série" options={filterChoices(all.map(seriesName))} value={series} onChange={setSeries} />
            <FilterMenu label="Catégorie" options={filterChoices(all.map(categoryName))} value={category} onChange={setCategory} />
            <FilterMenu
              label="Semaine"
              options={seasonWeekOptions(all.map((race) => race.season_week))}
              value={week}
              onChange={(next) => {
                setWeek(next);
                setFolded(next, false); // choisie, elle se montre
              }}
            />
          </>
        }
      />
      {groups.length === 0 ? (
        <EmptyState title="Aucune course pour ces filtres." />
      ) : (
        groups.map((group) => (
          <Section
            key={group.key}
            title={group.week ? seasonWeekLabel(group.week) : 'Date inconnue'}
            {...(group.week ? { subtitle: seasonWeekDate(group.week) } : {})}
            fold={{ open: !folded.has(group.key), onToggle: () => setFolded(group.key, !folded.has(group.key)) }}
          >
            <RaceCardGrid>
              {group.items.map((race) => (
                <RaceCard
                  key={race.id}
                  track={trackName(race)}
                  car={carName(race)}
                  when={formatDateTime(race.date)}
                  start={race.grille}
                  finish={race.arrivee}
                  moments={race.moments}
                  thumbnail={thumbnailOf(race)}
                  figures={[
                    { label: 'Mon meilleur tour', value: formatLapTime(race.meilleur_tour_s) },
                    { label: 'Écart au meilleur tour', value: <GapText seconds={race.ecart_meilleur_tour_s} />, info: GAP_INFO },
                  ]}
                  onOpen={() => onOpenRace(race.id)}
                />
              ))}
            </RaceCardGrid>
          </Section>
        ))
      )}
    </Stack>
  );
}
