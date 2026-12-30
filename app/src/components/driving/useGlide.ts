import { useEffect, useRef, useState } from 'react';
import type { Span } from '@/lib/drivenLap';
import { viewBetween, type View } from '@/lib/mapView';

/** Ce que montre l'écran : la vue de la carte, et le bout de tour déroulé dessous. */
export interface Frame {
  view: View;
  span: Span;
}

const GLIDE_MS = 420;

/** Glisse jusqu'à `target`, d'où qu'on soit ; quand la carte change de largeur, elle y est tout de suite. */
export function useGlide(target: Frame, width: number): Frame {
  const [shown, setShown] = useState({ frame: target, width });
  const current = useRef(target);
  const jump = shown.width !== width;
  useEffect(() => {
    const show = (frame: Frame) => {
      current.current = frame;
      setShown({ frame, width });
    };
    if (jump || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      show(target);
      return;
    }
    if (current.current === target) return;
    const [from, start] = [current.current, performance.now()];
    let next = requestAnimationFrame(function glide(now) {
      const share = Math.min(1, (now - start) / GLIDE_MS);
      const eased = share * share * (3 - 2 * share);
      const end = (i: 0 | 1) => from.span[i] + (target.span[i] - from.span[i]) * eased;
      show(share < 1 ? { view: viewBetween(from.view, target.view, eased), span: [end(0), end(1)] } : target);
      if (share < 1) next = requestAnimationFrame(glide);
    });
    return () => cancelAnimationFrame(next);
  }, [target, width, jump]);
  return jump ? target : shown.frame;
}
