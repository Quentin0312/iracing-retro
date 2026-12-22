// Clavier du lecteur vidéo : espace pour lecture ou pause, flèches gauche et droite pour 5 s, et les deux
// touches à droite de M pour une image (« , » et « ; » en AZERTY, « , » et « . » en QWERTY, comme YouTube).
import { useEffect, useRef, type RefObject } from 'react';

export interface PlayerKeys {
  toggle: () => void;
  back: () => void;
  forward: () => void;
  frame: (direction: -1 | 1) => void;
}

/**
 * Écoute le clavier pour le lecteur `ref`. Les touches agissent depuis le lecteur et depuis le reste de la
 * page (après un clic sur un moment de la frise, par exemple), sauf là où elles ont déjà un sens : un
 * champ, une liste, ou un élément atteint au clavier (Tab). Une fenêtre ouverte par-dessus la page garde
 * les touches pour elle, et depuis la page entière elles vont au premier lecteur.
 */
export function usePlayerKeys(ref: RefObject<HTMLElement | null>, keys: PlayerKeys | null): void {
  const latest = useRef(keys);
  useEffect(() => {
    latest.current = keys;
  });
  useEffect(() => {
    // Un focus posé à la souris ne réserve pas les touches ; un focus atteint avec Tab, si.
    let tabbed = false;
    const onPointer = () => {
      tabbed = false;
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Tab') tabbed = true;
      const player = ref.current;
      const actions = latest.current;
      const space = event.key === ' ';
      const frame = event.key === ',' ? -1 : event.key === ';' || event.key === '.' ? 1 : null;
      if (!player || !actions || !(space || frame !== null || event.key === 'ArrowLeft' || event.key === 'ArrowRight')) return;
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target instanceof HTMLElement ? event.target : document.body;
      const dialog = document.querySelector('dialog[open]');
      if (dialog && !dialog.contains(player)) return;
      const inside = player.contains(target);
      // Depuis le reste de la page, on ne pilote pas une vidéo qu'on ne voit pas : la page défile.
      if (!inside && !dialog) {
        const box = player.getBoundingClientRect();
        if (Math.min(box.bottom, window.innerHeight) - Math.max(box.top, 0) < box.height / 2) return;
      }
      const nowhere = target === document.body || target === dialog;
      if (nowhere) {
        if ((dialog ?? document).querySelector('[data-video-player]') !== player) return;
      } else {
        // La barre de lecture est à nous ; les autres champs et listes gardent leurs touches.
        const range = inside && target instanceof HTMLInputElement && target.type === 'range';
        // Le volume ne garde ses flèches que s'il a été atteint avec Tab : réglé à la souris, il les rend.
        const volume = range && 'ownArrows' in target.dataset;
        if (volume && tabbed && !space) return;
        if (!range && target.matches('input, select, textarea, [contenteditable="true"]')) return;
        if (tabbed && !range && (!inside || space)) return;
      }
      event.preventDefault();
      if (space) {
        if (!event.repeat) actions.toggle();
      } else if (frame !== null) actions.frame(frame);
      else if (event.key === 'ArrowLeft') actions.back();
      else actions.forward();
    };
    document.addEventListener('pointerdown', onPointer, true);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onPointer, true);
      document.removeEventListener('keydown', onKey);
    };
  }, [ref]);
}
