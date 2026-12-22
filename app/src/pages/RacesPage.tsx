// Page « Mes courses », validée par Quentin le 20/12 sur la maquette (spec de l'appli, section
// Mes courses) : toutes mes courses, la plus récente en haut, groupées par semaine, une carte par
// course ; filtres circuit, voiture, série, catégorie (demandée par Quentin le 20/12) et période en haut à droite. Un clic ouvre la course.
import { useMemo, useState } from 'react';
import { EmptyState, GapText, PageHeader, PeriodSelect, RaceCard, RaceCardGrid, Section, Select, Stack } from '@/components';
import { mediaUrl, useRaces } from '@/lib/api';
import { formatDateTime, formatLapTime, formatNumber } from '@/lib/format';
import type { Period } from '@/lib/period';
import { ALL, carName, categoryName, filterOptions, filterRaces, groupByWeek, raceTime, seriesName, trackName, type RaceEntry } from '@/lib/races';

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
  const [period, setPeriod] = useState<Period>('all');
  // L'heure de l'ouverture de la page : « Cette semaine » et les périodes partent d'elle.
  const [now] = useState(() => Date.now());

  const all = useMemo(() => (races.status === 'ready' ? races.data.courses : []), [races]);
  const groups = useMemo(() => groupByWeek(filterRaces(all, { track, car, category, series, period }, now), raceTime, now), [all, track, car, category, series, period, now]);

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
            <Select label="Circuit" options={filterOptions(all.map(trackName), 'Tous')} value={track} onChange={setTrack} />
            <Select label="Voiture" options={filterOptions(all.map(carName), 'Toutes')} value={car} onChange={setCar} />
            <Select label="Série" options={filterOptions(all.map(seriesName), 'Toutes')} value={series} onChange={setSeries} />
            <Select label="Catégorie" options={filterOptions(all.map(categoryName), 'Toutes')} value={category} onChange={setCategory} />
            <PeriodSelect value={period} onChange={setPeriod} />
          </>
        }
      />
      {groups.length === 0 ? (
        <EmptyState title="Aucune course pour ces filtres." />
      ) : (
        groups.map((group) => (
          <Section key={group.start ?? 'none'} title={group.label} subtitle={`${formatNumber(group.items.length)} ${group.items.length > 1 ? 'courses' : 'course'}`}>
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
