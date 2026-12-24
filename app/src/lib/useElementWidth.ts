import { useLayoutEffect, useRef, useState, type RefObject } from 'react';

/**
 * Largeur en pixels d'un élément, suivie quand la fenêtre ou le menu change. Un élément caché un instant garde sa
 * dernière largeur : rien n'est redessiné pour une largeur nulle (Playwright réduit la fenêtre à 1 × 1 le temps d'une
 * capture de la page entière, et photographiait parfois ce dessin-là).
 */
export function useElementWidth<T extends HTMLElement>(): [RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    setWidth(element.clientWidth);
    const observer = new ResizeObserver(() => {
      if (element.clientWidth > 0) setWidth(element.clientWidth);
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}
