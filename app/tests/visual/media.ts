import type { Page, Route } from '@playwright/test';

/** Sert une vidéo comme le serveur local : par morceaux (Range), ce qui permet d'avancer à un instant. */
export function fulfillVideo(route: Route, clip: Buffer): Promise<void> {
  const range = /^bytes=(\d+)-(\d*)$/.exec(route.request().headers()['range'] ?? '');
  if (!range) return route.fulfill({ contentType: 'video/webm', headers: { 'accept-ranges': 'bytes' }, body: clip });
  const start = Number(range[1]);
  const end = range[2] ? Math.min(Number(range[2]), clip.length - 1) : clip.length - 1;
  return route.fulfill({
    status: 206,
    contentType: 'video/webm',
    headers: { 'accept-ranges': 'bytes', 'content-range': `bytes ${start}-${end}/${clip.length}` },
    body: clip.subarray(start, end + 1),
  });
}

/** Une image montrée pendant la lecture : le fichier et l'instant dans ce fichier. */
export interface PlayedFrame {
  file: string;
  t: number;
}

/** Relève, image par image, ce que la vidéo montre pendant qu'elle joue (à lire avec playedFrames). */
export async function recordPlayback(page: Page): Promise<void> {
  await page.evaluate(() => {
    const frames: PlayedFrame[] = [];
    (window as unknown as { playedFrames: PlayedFrame[] }).playedFrames = frames;
    const look = () => {
      const video = document.querySelector('video');
      if (video && !video.paused && !video.seeking && video.readyState >= 2) {
        frames.push({ file: video.currentSrc.split('/').pop() ?? '', t: video.currentTime });
      }
      requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  });
}

export const playedFrames = (page: Page): Promise<PlayedFrame[]> =>
  page.evaluate(() => (window as unknown as { playedFrames: PlayedFrame[] }).playedFrames);
