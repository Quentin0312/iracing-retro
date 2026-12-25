// « Mes moments », une action à la fois (forme choisie par Quentin le 22/12, façon Shorts) : la vidéo démarre
// seule et tourne en boucle ; molette, doigt, flèches haut et bas, ou un clic sur celle qui dépasse, passent à la
// voisine. La page dit quelles actions, dans quel ordre, et donne ses filtres, posés au-dessus ; ici, seulement
// la lecture et le défilement. Page web privée, PC éteint : les images des moments se parcourent, et le bouton qui
// l'allume est sur celle qu'on regarde ; la vidéo part toute seule dès qu'il répond.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { canWake, IDLE_MS, isOnPc, useKeepPcOn, usePc, wakePc } from '@/lib/pc';
import { usePhone } from '@/lib/usePhone';
import { useFullscreen } from '@/lib/player/useFullscreen';
import { UNREADABLE_VIDEO, usePlayback, type PlaybackControls } from '@/lib/player/usePlayback';
import { usePlayerKeys } from '@/lib/player/usePlayerKeys';
import { isSilent, toggledSound, useVideoSound, type VideoSound } from '@/lib/player/videoSound';
import { EmptyState } from './EmptyState';
import { Icon, type IconName } from './Icon';
import { Highlight, Places, type MomentFacts } from './MomentFacts';
import { MomentShape } from './MomentShape';
import styles from './MomentsFeed.module.css';
import { PcGate } from './player/PcGate';

export interface FeedItem extends MomentFacts {
  id: string;
  /** L'action en toutes lettres, au survol et pour les lecteurs d'écran. */
  sentence: string;
  track: string | null;
  /** La partie de la vidéo à passer en boucle, en secondes dans le fichier. */
  clip: { src: string; from: number; to: number };
  /** Son image, tant que la vidéo n'est pas là : page web privée seulement. */
  image?: string | null;
  favorite: boolean;
}

export interface MomentsFeedProps {
  items: readonly FeedItem[];
  index: number;
  onIndex: (index: number) => void;
  onFavorite: (id: string, favorite: boolean) => void;
  /** Copie la vidéo de l'action, prête à coller ; sans elle, pas de bouton. */
  onShare?: (id: string) => void;
  /** Où en est la copie demandée. */
  sharing?: { id: string; state: 'busy' | 'done' } | null;
  /** Les filtres de la page, sur une ligne au-dessus de la vidéo. */
  filters?: ReactNode;
  /** À la place de la vidéo quand la liste est vide. */
  empty?: ReactNode;
  /** Une étoile que le serveur n'a pas gardée, par exemple. */
  alert?: string | null;
  /** Dans une page parmi d'autres blocs (catalogue) : une hauteur fixe, et les flèches restent à la page. */
  framed?: boolean;
}

/** Un geste de molette ou de pavé tactile envoie une rafale d'événements : une seule action par rafale. */
const WHEEL_QUIET_MS = 160;
const WHEEL_MIN = 4;
const KEY_STEP_S = 5;
/** Au doigt, un glissement plus long et plutôt vertical change d'action ; plus court, c'est un appui. */
const SWIPE_MIN_PX = 40;

export function MomentsFeed({ items, index, onIndex, onFavorite, onShare, sharing = null, filters, empty, alert, framed = false }: MomentsFeedProps) {
  const phone = usePhone();
  // Téléphone tenu en hauteur : la place du dessous montre les deux suivantes, avec leur texte sous la vidéo.
  const upright = phone === 'upright';
  const stage = useRef<HTMLDivElement>(null);
  const active = useRef<PlaybackControls | null>(null);
  const [sound, changeSound] = useVideoSound();
  // Le navigateur refuse le son tant que je n'ai rien cliqué : la vidéo part muette, et le bouton le dit.
  const [refused, setRefused] = useState(false);
  const heard: VideoSound = refused ? { ...sound, muted: true } : sound;
  const current = items[index];
  const onPc = items.some((item) => isOnPc(item.clip.src));
  const pc = usePc(onPc);
  const asleep = onPc && pc?.state !== 'on';
  const wake = () => {
    if (pc && canWake(pc)) wakePc();
  };

  const go = useCallback((step: -1 | 1) => {
    const next = index + step;
    if (next >= 0 && next < items.length) onIndex(next);
  }, [index, items.length, onIndex]);
  const latestGo = useRef(go);
  useEffect(() => {
    latestGo.current = go;
  });

  useEffect(() => {
    const element = stage.current;
    if (!element) return undefined;
    let last = -Infinity;
    let total = 0;
    let gone = false;
    const onWheel = (event: WheelEvent) => {
      if (event.ctrlKey) return;
      event.preventDefault();
      if (event.timeStamp - last > WHEEL_QUIET_MS) {
        total = 0;
        gone = false;
      }
      last = event.timeStamp;
      total += event.deltaY;
      if (gone || Math.abs(total) < WHEEL_MIN) return;
      gone = true;
      latestGo.current(total > 0 ? 1 : -1);
    };
    const onKey = (event: KeyboardEvent) => {
      if (framed && !element.contains(document.activeElement)) return;
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || document.querySelector('dialog[open]')) return;
      const step = event.key === 'ArrowDown' || event.key === 'PageDown' ? 1 : event.key === 'ArrowUp' || event.key === 'PageUp' ? -1 : null;
      if (step === null) return;
      event.preventDefault();
      if (!event.repeat) latestGo.current(step);
    };
    let from: { x: number; y: number } | null = null;
    const onTouchStart = ({ touches }: TouchEvent) => {
      const [finger] = touches;
      from = finger && touches.length === 1 ? { x: finger.clientX, y: finger.clientY } : null;
    };
    const onTouchEnd = ({ changedTouches }: TouchEvent) => {
      const [finger] = changedTouches;
      if (!from || !finger) return;
      const x = finger.clientX - from.x;
      const y = finger.clientY - from.y;
      from = null;
      if (Math.abs(y) > SWIPE_MIN_PX && Math.abs(y) > Math.abs(x)) latestGo.current(y < 0 ? 1 : -1);
    };
    // Écouté à la main : React pose la molette en passif, et la page bougerait avec.
    element.addEventListener('wheel', onWheel, { passive: false });
    element.addEventListener('touchstart', onTouchStart, { passive: true });
    element.addEventListener('touchend', onTouchEnd, { passive: true });
    document.addEventListener('keydown', onKey);
    return () => {
      element.removeEventListener('wheel', onWheel);
      element.removeEventListener('touchstart', onTouchStart);
      element.removeEventListener('touchend', onTouchEnd);
      document.removeEventListener('keydown', onKey);
    };
  }, [framed]);

  usePlayerKeys(stage, {
    toggle: () => (asleep ? wake() : active.current?.toggle()),
    back: () => active.current?.skip(-KEY_STEP_S),
    forward: () => active.current?.skip(KEY_STEP_S),
    frame: (direction) => active.current?.stepFrame(direction),
  });
  const toggleFullscreen = useFullscreen(stage);
  return (
    <div className={styles.screen} data-phone={phone ?? undefined} data-framed={framed} data-full-page={framed ? undefined : ''}>
    {filters && <div className={styles.filters}>{filters}</div>}
    <div ref={stage} className={styles.stage} data-video-player>
      {!current && <div className={styles.empty}>{empty}</div>}
      {/* Seules les voisines sont montées : la suivante est déjà chargée quand on y passe. */}
      {items.slice(Math.max(0, index - 1), index + (upright ? 3 : 2)).map((item) => {
        const offset = items.indexOf(item) - index;
        return (
          <Slide
            key={item.id}
            item={item}
            offset={offset}
            captioned={upright}
            onPc={onPc}
            asleep={asleep}
            sound={heard}
            onControls={(controls) => {
              active.current = controls;
            }}
            onRefused={() => setRefused(true)}
            onPick={() => onIndex(index + offset)}
          />
        );
      })}
      {/* Une seule fois, par-dessus : ils ne bougent pas et gardent le focus d'une action à l'autre. */}
      {current && (
        <div className={styles.controls}>
        {asleep && pc && (
          <div className={styles.gate}>
            <PcGate status={pc} onWake={wake} />
          </div>
        )}
        <div className={styles.rail}>
          {onShare && <ShareButton state={sharing?.id === current.id ? sharing.state : null} disabled={sharing?.state === 'busy'} onClick={() => onShare(current.id)} />}
          <Round
            icon={current.favorite ? 'star-filled' : 'star'}
            label={current.favorite ? 'Retirer de mes favoris' : 'Garder dans mes favoris'}
            pressed={current.favorite}
            large
            onClick={() => onFavorite(current.id, !current.favorite)}
          />
          {!asleep && (
            <>
              <Round
                icon={isSilent(heard) ? 'muted' : 'volume'}
                label={isSilent(heard) ? 'Remettre le son' : 'Couper le son'}
                onClick={() => {
                  setRefused(false);
                  changeSound(refused ? { volume: sound.volume || 1, muted: false } : toggledSound(sound));
                }}
              />
              <Round icon="fullscreen" label="Plein écran" onClick={toggleFullscreen} />
            </>
          )}
        </div>
        </div>
      )}
      {alert && (
        <span role="alert" className={styles.alert}>
          {alert}
        </span>
      )}
    </div>
    </div>
  );
}

interface SlideProps {
  item: FeedItem;
  /** 0 : celle qu'on regarde ; -1 et 1 : ses voisines, qui dépassent. */
  offset: number;
  /** Le texte reste sous la vidéo, même pour ses voisines. */
  captioned: boolean;
  /** Sa vidéo se lit sur le PC, par le réseau : une voisine ne charge que son début, la suivante seulement. */
  onPc: boolean;
  /** Ce PC dort : l'image seule. */
  asleep: boolean;
  sound: VideoSound;
  /** Les commandes de celle qu'on regarde, pour le clavier ; `null` quand on la quitte. */
  onControls: (controls: PlaybackControls | null) => void;
  onRefused: () => void;
  onPick: () => void;
}

function Slide({ item, offset, captioned, onPc, asleep, sound, onControls, onRefused, onPick }: SlideProps) {
  const active = offset === 0;
  return (
    <article className={styles.slide} data-offset={offset} aria-hidden={!active} aria-label={active ? item.sentence : undefined} onClick={active ? undefined : onPick}>
      {item.image && <img className={styles.image} src={item.image} alt="" />}
      {active && asleep && <div className={styles.shade} />}
      {!asleep && (!onPc || offset === 0 || offset === 1) && (
        <SlideVideo item={item} active={active} onPc={onPc} sound={sound} onControls={onControls} onRefused={onRefused} />
      )}
      {(active || captioned) && (
        <div className={styles.caption} title={[item.sentence, item.highlight?.sentence].filter(Boolean).join('\n')}>
          <span className={styles.title}>
            <MomentShape kind={item.kind} />
            <span className={styles.name}>{item.name}</span>
            {item.places !== null && (
              <span className={styles.places}>
                <Places places={item.places} />
              </span>
            )}
          </span>
          <span className={styles.where}>
            {item.track && <span>{item.track}</span>}
            {item.corner && <Corner name={item.corner} />}
            {item.highlight && <Highlight highlight={item.highlight} iconSize={26} />}
          </span>
        </div>
      )}
    </article>
  );
}

function SlideVideo({ item, active, onPc, sound, onControls, onRefused }: Pick<SlideProps, 'item' | 'onPc' | 'sound' | 'onControls' | 'onRefused'> & { active: boolean }) {
  const { from, to, src } = item.clip;
  const segments = useMemo(() => [{ src, videoStart: 0, from, to }], [src, from, to]);
  const { videoRef, videoProps, playing, failed, position, duration, controls } = usePlayback({ segments, sound, autoPlay: active, loop: true, pauseWhenHidden: true, onSoundRefused: onRefused });
  // La boucle ne finit jamais seule : sans un geste pendant une demi-heure, elle s'arrête, et le PC peut s'éteindre.
  const [gestures, setGestures] = useState(0);
  const [idle, setIdle] = useState(false);
  useKeepPcOn(onPc && active && !idle, playing);
  useEffect(() => {
    if (!onPc || !active) return undefined;
    const timer = window.setTimeout(() => {
      setIdle(true);
      videoRef.current?.pause();
    }, IDLE_MS);
    return () => {
      window.clearTimeout(timer);
      setIdle(false);
    };
  }, [onPc, active, gestures, videoRef]);
  const toggle = () => {
    setGestures((n) => n + 1);
    controls.toggle();
  };
  useEffect(() => {
    if (!active) return undefined;
    onControls({ ...controls, toggle });
    return () => onControls(null);
  });

  return (
    <>
      <video
        ref={videoRef}
        {...videoProps}
        className={styles.video}
        preload={onPc && !active ? 'metadata' : 'auto'}
        playsInline
        aria-label={item.sentence}
        onClick={active ? toggle : undefined}
      />
      {active && (
        <>
          <div className={styles.shade} />
          {failed ? (
            <div className={styles.failed}>
              <EmptyState title={UNREADABLE_VIDEO} />
            </div>
          ) : (
            !playing && (
              <span className={styles.paused}>
                <Icon name="play" size={40} />
              </span>
            )
          )}
          <span className={styles.progress}>
            <span className={styles.done} style={{ transform: `scaleX(${Math.min(1, position / duration)})` }} />
          </span>
        </>
      )}
    </>
  );
}

/** Un vrai nom se comprend seul à côté du circuit ; un numéro a besoin de son icône. */
function Corner({ name }: { name: string }) {
  const numbered = /^\d+$/.test(name);
  return (
    <span className={styles.corner} title="Virage">
      {numbered && <Icon name="corner" size={18} />}
      {name}
    </span>
  );
}

const SHARE_LABELS = { idle: 'Copier la vidéo', busy: 'Copie de la vidéo', done: 'Vidéo copiée' };

/** La copie prend quelques secondes : l'icône attend, puis devient une coche. */
function ShareButton({ state, disabled, onClick }: { state: 'busy' | 'done' | null; disabled: boolean; onClick: () => void }) {
  const label = SHARE_LABELS[state ?? 'idle'];
  return (
    <span className={styles.share} data-state={state ?? 'idle'}>
      <span role="status" className={styles.shared}>
        {state === 'done' && label}
      </span>
      <Round icon={state === 'done' ? 'check' : 'share'} label={label} disabled={disabled} onClick={onClick} />
    </span>
  );
}

function Round({ icon, label, pressed, large = false, disabled = false, onClick }: { icon: IconName; label: string; pressed?: boolean; large?: boolean; disabled?: boolean; onClick: () => void }) {
  return (
    <button type="button" className={styles.round} data-large={large} aria-label={label} aria-pressed={pressed} title={label} disabled={disabled} onClick={onClick}>
      <Icon name={icon} size={large ? 28 : 24} />
    </button>
  );
}
