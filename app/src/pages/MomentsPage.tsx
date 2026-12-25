// Page « Mes moments » : mes plus belles actions de toutes les courses, la plus récente d'abord, pour les
// revoir ; mes erreurs restent dans les pages d'analyse. Une seule vue (demande de Quentin du 22/12) : une
// action à la fois, en grand (MomentsFeed), et les filtres au-dessus. Le filtre par action sert de légende
// aux marques, celles de la frise.
import { useMemo, useRef, useState } from 'react';
import { Button, EmptyState, FilterMenu, Inline, MomentShape, MomentsFeed, OfflineState, PageHeader, PhoneFilters, SegmentedControl, StarToggle, type FeedItem } from '@/components';
import { mediaUrl, postAction, useMoments } from '@/lib/api';
import {
  chooseFilter,
  cornerLabel,
  facetOptions,
  filterMoments,
  groupOf,
  highlightOf,
  MOMENT_GROUPS,
  momentClip,
  momentName,
  momentSentence,
  NO_FILTER,
  placesOf,
  shapeOf,
  type FineMoment,
  type MomentFacet,
  type MomentFilters,
  type MomentGroup,
} from '@/lib/moments';
import { trackLabel } from '@/lib/format';
import { ALL } from '@/lib/races';
import { isRemote } from '@/lib/remote';
import { usePhone } from '@/lib/usePhone';

const TITLE = 'Mes moments';

const MENUS: readonly { id: MomentFacet; label: string }[] = [
  { id: 'track', label: 'Circuit' },
  { id: 'car', label: 'Voiture' },
  { id: 'race', label: 'Course' },
  { id: 'week', label: 'Semaine' },
];

function feedItem(moment: FineMoment): FeedItem {
  return {
    id: moment.id,
    kind: shapeOf(moment),
    name: momentName(moment),
    places: placesOf(moment),
    corner: cornerLabel(moment),
    highlight: moment.highlight ? highlightOf(moment.highlight) : null,
    sentence: momentSentence(moment),
    track: trackLabel(moment.track),
    clip: momentClip(moment, mediaUrl),
    image: moment.image ? mediaUrl(moment.image) : null,
    favorite: moment.favorite,
  };
}

interface Choice {
  filters: MomentFilters;
  group: MomentGroup | typeof ALL;
  favorites: boolean;
}

const EVERYTHING: Choice = { filters: NO_FILTER, group: ALL, favorites: false };

const inGroup = (group: Choice['group']) => (m: FineMoment) => group === ALL || groupOf(m) === group;

export function MomentsPage() {
  const view = useMoments();
  const phone = usePhone() !== null;
  const [choice, setChoice] = useState(EVERYTHING);
  // L'action que je regarde, par son identifiant : une nouvelle analyse peut en ajouter devant elle.
  const [watched, setWatched] = useState<string | null>(null);
  // Les étoiles posées ou retirées depuis l'ouverture de la page ; le serveur les garde.
  const [stars, setStars] = useState<ReadonlyMap<string, boolean>>(new Map());
  // Les favoris au moment où je les filtre : une étoile retirée ne fait pas partir l'action que je regarde.
  const [starred, setStarred] = useState<ReadonlySet<string>>(new Set());
  const [failed, setFailed] = useState<string | null>(null);
  const [sharing, setSharing] = useState<{ id: string; state: 'busy' | 'done' } | null>(null);

  const all = useMemo(
    () => (view.status === 'ready' ? view.data.moments.map((m) => ({ ...m, favorite: stars.get(m.id) ?? m.favorite })) : []),
    [view, stars],
  );
  const kept = useMemo(() => filterMoments(all, choice.filters), [all, choice.filters]);
  const counted = choice.favorites ? kept.filter((m) => starred.has(m.id)) : kept;
  const shown = counted.filter(inGroup(choice.group));
  const first = shown[0]?.id ?? null;
  if (watched === null && first !== null) setWatched(first);

  /** Un nouveau choix repart de la première action. */
  const choose = (change: Partial<Choice>) => {
    const next = { ...choice, ...change };
    if (next.favorites) setStarred(new Set(all.filter((m) => m.favorite).map((m) => m.id)));
    setChoice(next);
    setWatched(null);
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
      setFailed(`Étoile pas gardée : ${result.message}`);
    });
  };

  const share = async (id: string) => {
    setFailed(null);
    setSharing({ id, state: 'busy' });
    const result = await postAction('/api/moments/share', { id });
    setSharing(result.ok ? { id, state: 'done' } : null);
    if (!result.ok) setFailed(`Vidéo pas copiée : ${result.message}`);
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
          <OfflineState />
        ) : (
          <EmptyState title="Mes moments ne se lisent pas." />
        )}
      </>
    );
  }

  const star = (
    <StarToggle
      label="Mes favoris seulement"
      count={kept.filter((m) => m.favorite && inGroup(choice.group)(m)).length}
      on={choice.favorites}
      onChange={(favorites) => choose({ favorites })}
    />
  );
  const menus = MENUS.map(({ id, label }) => (
    <FilterMenu
      key={id}
      label={label}
      options={facetOptions(all, choice.filters, id)}
      value={choice.filters[id]}
      onChange={(value) => choose({ filters: chooseFilter(all, choice.filters, id, value) })}
    />
  ));

  return (
    <MomentsFeed
      items={shown.map(feedItem)}
      index={Math.max(0, shown.findIndex((m) => m.id === watched))}
      onIndex={(next) => setWatched(shown[next]?.id ?? null)}
      onFavorite={setFavorite}
      // La copie va dans le presse-papiers du PC : rien à coller depuis la page web.
      {...(!isRemote && { onShare: (id: string) => void share(id) })}
      sharing={sharing}
      alert={failed}
      empty={
        <EmptyState title={choice.favorites ? 'Aucun favori ici.' : 'Aucune action ici.'}>
          <Button onClick={() => choose(EVERYTHING)}>Enlever les filtres</Button>
        </EmptyState>
      }
      filters={
        phone ? (
          <PhoneFilters
            marks={MOMENT_GROUPS.map((g) => ({ id: g.id, label: g.label, shape: g.shape }))}
            value={choice.group === ALL ? null : choice.group}
            onChange={(group) => choose({ group: group ?? ALL })}
            star={star}
            chosen={MENUS.some(({ id }) => choice.filters[id] !== ALL)}
          >
            {menus}
          </PhoneFilters>
        ) : (
        <>
          <Inline>
            <SegmentedControl
              label="Action"
              options={[
                { id: ALL, label: 'Toutes', count: counted.length },
                ...MOMENT_GROUPS.map((g) => ({ id: g.id, label: g.label, mark: <MomentShape kind={g.shape} />, count: counted.filter(inGroup(g.id)).length })),
              ]}
              value={choice.group}
              onChange={(group) => choose({ group })}
            />
            {star}
          </Inline>
          <Inline>
            {menus}
          </Inline>
        </>
        )
      }
    />
  );
}
