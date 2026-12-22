// Page « Mes moments » (contenu accepté par Quentin le 22/12, spec de l'appli) : mes plus belles actions de
// toutes les courses, la plus récente en haut, pour les revoir ; mes erreurs restent dans les pages d'analyse.
// Une action à la fois, en grand (MomentsFeed, image choisie par Quentin le 22/12) ; le carré ouvre la grille,
// qui filtre et retrouve : un clic sur une carte y revient, avec les seules actions filtrées. Le filtre par
// action sert de légende aux marques, celles de la frise.
import { useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  Button,
  EmptyState,
  Inline,
  MomentCard,
  MomentShape,
  MomentsFeed,
  PageHeader,
  PeriodSelect,
  RaceCardGrid,
  Section,
  SegmentedControl,
  Select,
  Stack,
  StarToggle,
  type MomentFacts,
} from '@/components';
import { mediaUrl, postAction, useMoments, useVideoLead } from '@/lib/api';
import { formatDate, formatDateTime } from '@/lib/format';
import {
  cornerLabel,
  filterMoments,
  groupOf,
  highlightOf,
  MOMENT_GROUPS,
  momentClip,
  momentName,
  momentSections,
  momentSentence,
  placesOf,
  shapeOf,
  trackLabel,
  type FineMoment,
  type MomentGroup,
} from '@/lib/moments';
import type { Period } from '@/lib/period';
import { ALL, filterOptions } from '@/lib/races';

const TITLE = 'Mes moments';

function factsOf(moment: FineMoment): MomentFacts {
  return {
    kind: shapeOf(moment),
    name: momentName(moment),
    places: placesOf(moment),
    corner: cornerLabel(moment),
    highlight: moment.highlight ? highlightOf(moment.highlight) : null,
  };
}

export interface MomentsPageProps {
  /** La grille à la place d'une action à la fois. */
  grid: boolean;
  onGrid: (grid: boolean) => void;
}

export function MomentsPage({ grid, onGrid }: MomentsPageProps) {
  const view = useMoments();
  const videoLead = useVideoLead();
  const [group, setGroup] = useState<MomentGroup | typeof ALL>(ALL);
  const [track, setTrack] = useState<string>(ALL);
  const [car, setCar] = useState<string>(ALL);
  const [period, setPeriod] = useState<Period>('all');
  const [onlyFavorites, setOnlyFavorites] = useState(false);
  // Les étoiles posées ou retirées depuis l'ouverture de la page ; le serveur les garde.
  const [stars, setStars] = useState<ReadonlyMap<string, boolean>>(new Map());
  const [failed, setFailed] = useState<string | null>(null);
  // La liste qui défile, figée à l'ouverture : une étoile retirée n'en sort pas l'action qu'on regarde.
  const [feed, setFeed] = useState<{ ids: readonly string[] | null; index: number }>({ ids: null, index: 0 });
  // La grille se retrouve là où je l'ai quittée.
  const gridScroll = useRef(0);
  useLayoutEffect(() => {
    if (grid) window.scrollTo(0, gridScroll.current);
  }, [grid]);
  const [now] = useState(() => Date.now());

  const all = useMemo(
    () => (view.status === 'ready' ? view.data.moments.map((m) => ({ ...m, favorite: stars.get(m.id) ?? m.favorite })) : []),
    [view, stars],
  );
  const kept = useMemo(() => filterMoments(all, { track, car, period, favorites: onlyFavorites }, now), [all, track, car, period, onlyFavorites, now]);
  const favorites = useMemo(() => filterMoments(all, { track, car, period, favorites: true }, now).length, [all, track, car, period, now]);
  const shown = useMemo(() => (group === ALL ? kept : kept.filter((m) => groupOf(m) === group)), [kept, group]);
  const sections = useMemo(() => momentSections(shown, now), [shown, now]);
  // Le défilement suit l'ordre des cartes à l'écran.
  const ordered = useMemo(() => sections.flatMap((s) => s.items), [sections]);
  const byId = useMemo(() => new Map(all.map((m) => [m.id, m])), [all]);
  const recent = useMemo(() => momentSections(all, now).flatMap((s) => s.items), [all, now]);
  const watch = (index: number) => {
    gridScroll.current = window.scrollY;
    setFeed({ ids: ordered.map((m) => m.id), index });
    onGrid(false);
  };

  // Une demande à la fois, dans l'ordre des clics : deux clics rapides ne se croisent pas en route. Un échec
  // ne défait que le dernier choix, jamais un clic plus récent.
  const pending = useRef<Promise<void>>(Promise.resolve());
  const lastClick = useRef(new Map<string, number>());
  /** Ce que le serveur a gardé depuis l'ouverture : c'est là qu'on revient après un échec. */
  const saved = useRef(new Map<string, boolean>());
  const setFavorite = (id: string, favorite: boolean) => {
    const put = (value: boolean) => setStars((previous) => new Map(previous).set(id, value));
    const stored = view.status === 'ready' && view.data.moments.some((m) => m.id === id && m.favorite);
    const click = (lastClick.current.get(id) ?? 0) + 1;
    lastClick.current.set(id, click);
    put(favorite);
    setFailed(null);
    pending.current = pending.current.then(async () => {
      const result = await postAction('/api/moments/favorite', { id, favorite });
      if (result.ok) saved.current.set(id, favorite);
      if (result.ok || lastClick.current.get(id) !== click) return;
      put(saved.current.get(id) ?? stored);
      setFailed(result.message);
    });
  };

  if (view.status !== 'ready' || all.length === 0) {
    return (
      <>
        <PageHeader title={TITLE} />
        {view.status === 'loading' ? (
          <EmptyState title="Chargement de mes moments…" />
        ) : view.status === 'ready' ? (
          <EmptyState title="Aucune belle action filmée pour l’instant." />
        ) : view.kind === 'offline' ? (
          <EmptyState title="L’appli ne trouve pas ses données.">Le serveur des données ne répond pas : le lancer avec python -m iretro.server.</EmptyState>
        ) : (
          <EmptyState title="Mes moments ne se lisent pas." />
        )}
      </>
    );
  }

  if (!grid) {
    const list = feed.ids ? feed.ids.flatMap((id) => byId.get(id) ?? []) : recent;
    return (
      <MomentsFeed
        items={list.map((moment) => ({
          ...factsOf(moment),
          id: moment.id,
          sentence: momentSentence(moment),
          track: trackLabel(moment.track),
          clip: momentClip(moment, mediaUrl, videoLead),
          favorite: moment.favorite,
        }))}
        index={Math.min(feed.index, list.length - 1)}
        onIndex={(index) => setFeed((previous) => ({ ...previous, index }))}
        onFavorite={setFavorite}
        onGrid={() => onGrid(true)}
        alert={failed && `Étoile pas gardée : ${failed}`}
      />
    );
  }
  return (
    <Stack>
      <PageHeader
        title={TITLE}
        filters={
          <>
            <Select label="Circuit" options={filterOptions(all.map((m) => m.track ?? ''), 'Tous')} value={track} onChange={setTrack} />
            <Select label="Voiture" options={filterOptions(all.map((m) => m.car ?? ''), 'Toutes')} value={car} onChange={setCar} />
            <PeriodSelect value={period} onChange={setPeriod} />
            <Button variant="primary" icon="play" disabled={ordered.length === 0} onClick={() => watch(0)}>
              Tout lire
            </Button>
          </>
        }
      />
      <Inline>
        <SegmentedControl
          label="Action"
          options={[
            { id: ALL, label: 'Toutes', count: kept.length },
            ...MOMENT_GROUPS.map((g) => ({ id: g.id, label: g.label, mark: <MomentShape kind={g.shape} />, count: kept.filter((m) => groupOf(m) === g.id).length })),
          ]}
          value={group}
          onChange={setGroup}
        />
        <StarToggle label="Mes préférés seulement" count={favorites} on={onlyFavorites} onChange={setOnlyFavorites} />
        {failed && <span role="alert">{`Étoile pas gardée : ${failed}`}</span>}
      </Inline>
      {shown.length === 0 ? (
        <EmptyState title={onlyFavorites ? 'Aucun préféré pour ces filtres.' : 'Aucune action pour ces filtres.'} />
      ) : (
        sections.map((section) => (
          <Section key={section.key} title={trackLabel(section.track) ?? 'Circuit inconnu'} subtitle={section.week}>
            <RaceCardGrid>
              {section.items.map((moment) => (
                <MomentCard
                  key={moment.id}
                  {...factsOf(moment)}
                  sentence={momentSentence(moment)}
                  lap={moment.lap != null && groupOf(moment) !== 'line' ? moment.lap : null}
                  when={formatDate(moment.date ? new Date(moment.date) : null, 'day-month')}
                  whenDetail={formatDateTime(moment.date)}
                  thumbnail={{ src: mediaUrl(moment.video.path), at: moment.video.start_s + Math.max(0, moment.peak_s - moment.start_s) }}
                  favorite={moment.favorite}
                  onFavorite={(favorite) => setFavorite(moment.id, favorite)}
                  onOpen={() => watch(ordered.indexOf(moment))}
                />
              ))}
            </RaceCardGrid>
          </Section>
        ))
      )}
    </Stack>
  );
}
