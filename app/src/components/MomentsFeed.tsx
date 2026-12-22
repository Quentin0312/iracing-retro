// « Mes moments », une action à la fois (forme choisie par Quentin le 22/12, façon Shorts) : la vidéo démarre
// seule et tourne en boucle ; molette, flèches haut et bas, ou un clic sur celle qui dépasse, passent à la
// voisine. La page dit quelles actions, dans quel ordre, et donne ses filtres, posés au-dessus ; ici, seulement
// la lecture et le défilement.
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { neighbourFrame } from '@/lib/race';
import { usePlayerKeys } from '@/lib/usePlayerKeys';
import { isSilent, toggledSound, useVideoSound, type VideoSound } from '@/lib/videoSound';
import { Icon, type IconName } from './Icon';
import { Highlight, Places, type MomentFacts } from './MomentFacts';
import { MomentShape } from './MomentShape';
import styles from './MomentsFeed.module.css';

export interface FeedItem extends MomentFacts {
  id: string;
  /** L'action en toutes lettres, au survol et pour les lecteurs d'écran. */
  sentence: string;
  track: string | null;
  /** La partie de la vidéo à passer en boucle, en secondes dans le fichier. */
  clip: { src: string; from: number; to: number };
  favorite: boolean;
}

export interface MomentsFeedProps {
  items: readonly FeedItem[];
  index: number;
  onIndex: (index: number) => void;
  onFavorite: (id: string, favorite: boolean) => void;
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

export function MomentsFeed({ items, index, onIndex, onFavorite, filters, empty, alert, framed = false }: MomentsFeedProps) {
  const stage = useRef<HTMLDivElement>(null);
  const active = useRef<HTMLVideoElement | null>(null);
  const [sound, changeSound] = useVideoSound();
  // Le navigateur refuse le son tant que je n'ai rien cliqué : la vidéo part muette, et le bouton le dit.
  const [refused, setRefused] = useState(false);
  const heard: VideoSound = refused ? { ...sound, muted: true } : sound;
  const current = items[index];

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
    // Écouté à la main : React pose la molette en passif, et la page bougerait avec.
    element.addEventListener('wheel', onWheel, { passive: false });
    document.addEventListener('keydown', onKey);
    return () => {
      element.removeEventListener('wheel', onWheel);
      document.removeEventListener('keydown', onKey);
    };
  }, [framed]);

  const move = (to: (t: number) => number) => {
    const video = active.current;
    if (video && current) video.currentTime = Math.min(Math.max(to(video.currentTime), current.clip.from), current.clip.to - 0.05);
  };
  usePlayerKeys(stage, {
    toggle: () => toggle(active.current),
    back: () => move((t) => t - KEY_STEP_S),
    forward: () => move((t) => t + KEY_STEP_S),
    frame: (direction) => {
      active.current?.pause();
      move((t) => neighbourFrame(t, direction));
    },
  });

  const toggleFullscreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void stage.current?.requestFullscreen();
  };

  return (
    <div className={styles.screen} data-framed={framed} data-full-page={framed ? undefined : ''}>
    {filters && <div className={styles.filters}>{filters}</div>}
    <div ref={stage} className={styles.stage} data-video-player>
      {!current && <div className={styles.empty}>{empty}</div>}
      {/* Seules les voisines sont montées : la suivante est déjà chargée quand on y passe. */}
      {items.slice(Math.max(0, index - 1), index + 2).map((item) => {
        const offset = items.indexOf(item) - index;
        return (
          <Slide
            key={item.id}
            item={item}
            offset={offset}
            sound={heard}
            onVideo={(video) => {
              active.current = video;
            }}
            onRefused={() => setRefused(true)}
            onPick={() => go(offset < 0 ? -1 : 1)}
          />
        );
      })}
      {/* Une seule fois, par-dessus : ils ne bougent pas et gardent le focus d'une action à l'autre. */}
      {current && (
        <div className={styles.controls}>
        <div className={styles.rail}>
          <Round
            icon={current.favorite ? 'star-filled' : 'star'}
            label={current.favorite ? 'Retirer de mes favoris' : 'Garder dans mes favoris'}
            pressed={current.favorite}
            large
            onClick={() => onFavorite(current.id, !current.favorite)}
          />
          <Round
            icon={isSilent(heard) ? 'muted' : 'volume'}
            label={isSilent(heard) ? 'Remettre le son' : 'Couper le son'}
            onClick={() => {
              setRefused(false);
              changeSound(refused ? { volume: sound.volume || 1, muted: false } : toggledSound(sound));
            }}
          />
          <Round icon="fullscreen" label="Plein écran" onClick={toggleFullscreen} />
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

function toggle(video: HTMLVideoElement | null): void {
  if (!video) return;
  if (video.paused) void video.play().catch(() => undefined);
  else video.pause();
}

interface SlideProps {
  item: FeedItem;
  /** 0 : celle qu'on regarde ; -1 et 1 : ses voisines, qui dépassent. */
  offset: number;
  sound: VideoSound;
  onVideo: (video: HTMLVideoElement | null) => void;
  onRefused: () => void;
  onPick: () => void;
}

function Slide({ item, offset, sound, onVideo, onRefused, onPick }: SlideProps) {
  const ref = useRef<HTMLVideoElement>(null);
  const bar = useRef<HTMLSpanElement>(null);
  const [paused, setPaused] = useState(false);
  const active = offset === 0;
  const { from, to, src } = item.clip;

  useEffect(() => {
    const video = ref.current;
    if (!video) return;
    video.volume = sound.volume;
    video.muted = sound.muted;
  }, [sound.volume, sound.muted]);

  const callbacks = useRef({ onVideo, onRefused });
  useEffect(() => {
    callbacks.current = { onVideo, onRefused };
  });

  // Celle qu'on regarde part du début ; celle qu'on quitte s'arrête et y revient.
  useEffect(() => {
    const video = ref.current;
    if (!video) return undefined;
    const rewind = () => {
      video.currentTime = from;
    };
    if (video.readyState >= HTMLMediaElement.HAVE_METADATA) rewind();
    else video.addEventListener('loadedmetadata', rewind, { once: true });
    if (!active) return () => video.removeEventListener('loadedmetadata', rewind);
    callbacks.current.onVideo(video);
    let frame = 0;
    const loop = () => {
      if (bar.current) bar.current.style.transform = `scaleX(${Math.min(1, Math.max(0, (video.currentTime - from) / (to - from)))})`;
      frame = requestAnimationFrame(loop);
    };
    frame = requestAnimationFrame(loop);
    // Suivi par la vidéo et non par l'affichage, qui s'arrête quand la fenêtre est couverte.
    const onTime = () => {
      if (video.currentTime >= to) rewind();
    };
    video.addEventListener('timeupdate', onTime);
    // Appli réduite : silence, et reprise au retour.
    let resume = false;
    const onVisibility = () => {
      if (document.hidden) {
        resume = !video.paused;
        video.pause();
      } else if (resume) void video.play().catch(() => undefined);
    };
    document.addEventListener('visibilitychange', onVisibility);
    video.play().catch((error: unknown) => {
      if (!(error instanceof DOMException && error.name === 'NotAllowedError')) return;
      callbacks.current.onRefused();
      video.muted = true;
      void video.play().catch(() => undefined);
    });
    return () => {
      cancelAnimationFrame(frame);
      video.removeEventListener('timeupdate', onTime);
      document.removeEventListener('visibilitychange', onVisibility);
      video.removeEventListener('loadedmetadata', rewind);
      video.pause();
      callbacks.current.onVideo(null);
    };
  }, [active, from, to]);

  return (
    <article className={styles.slide} data-offset={offset} aria-hidden={!active} aria-label={active ? item.sentence : undefined}>
      <video
        ref={ref}
        className={styles.video}
        src={src}
        preload="auto"
        playsInline
        aria-label={item.sentence}
        onPlay={() => setPaused(false)}
        onPause={() => setPaused(true)}
        // Le fichier s'arrête avant la fin prévue : on boucle quand même.
        onEnded={(event) => {
          event.currentTarget.currentTime = from;
          if (active) void event.currentTarget.play().catch(() => undefined);
        }}
        onClick={() => (active ? toggle(ref.current) : onPick())}
      />
      {active && (
        <>
          <div className={styles.shade} />
          {paused && (
            <span className={styles.paused}>
              <Icon name="play" size={40} />
            </span>
          )}
          <div className={styles.caption} title={[item.sentence, item.highlight?.sentence].filter(Boolean).join('\n')}>
            <span className={styles.title}>
              <MomentShape kind={item.kind} />
              {item.name}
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
          <span className={styles.progress}>
            <span ref={bar} className={styles.done} />
          </span>
        </>
      )}
    </article>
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

function Round({ icon, label, pressed, large = false, onClick }: { icon: IconName; label: string; pressed?: boolean; large?: boolean; onClick: () => void }) {
  return (
    <button type="button" className={styles.round} data-large={large} aria-label={label} aria-pressed={pressed} title={label} onClick={onClick}>
      <Icon name={icon} size={large ? 28 : 24} />
    </button>
  );
}
