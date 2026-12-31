import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Background, runNotice, tooltip, type BackgroundView, type Notice } from './background';
import { iconPixels, iconPng } from './icon';
import { compareMissing, showNewlyMissing } from './pcCheck';

const IDLE: BackgroundView = { sim_open: false, moving: false, running: null, waiting: 0, can_run: true, last_run: null };
const RUNNING: BackgroundView = { ...IDLE, sim_open: true, running: { track: 'Oulton Park Circuit', progress: 0.452, step: { id: 'capture' } } };
const race = (id: string, track: string, reason: string | null = null) => ({ id, track, ready: reason === null, reason });
const finished = (ended: string, ...races: ReturnType<typeof race>[]): BackgroundView => ({ ...IDLE, last_run: { started: 'minuit', ended, blocked: false, races } });

describe('textes', () => {
  it('au survol : la course, l’étape et l’avancement', () => {
    expect(tooltip(IDLE)).toBe('Rétro iRacing');
    expect(tooltip(RUNNING)).toBe('Oulton Park\nFilmage dans iRacing, 45\u00a0%');
    expect(tooltip({ ...RUNNING, running: { track: null, progress: 0.02, step: null } })).toBe('Course\n2\u00a0%');
    expect(tooltip({ ...RUNNING, running: { track: 'Spa', progress: 0.5, stopping: true } })).toBe('Spa\nArrêt en cours');
  });

  it('à la fin : une course, plusieurs, un échec, rien', () => {
    expect(runNotice({ races: [race('a b', 'Spa')], blocked: false })).toEqual({ title: 'Course prête', body: 'Spa', route: 'course/a%20b' });
    expect(runNotice({ races: [race('a', 'Spa'), race('b', 'Spa'), race('c', 'Monza')], blocked: false })).toEqual({ title: '3 courses prêtes', body: 'Spa, Monza', route: 'courses' });
    expect(runNotice({ races: [race('a', 'Spa'), race('b', 'Monza', 'filming')], blocked: false })).toEqual({
      title: '1 course prête, 1 échec',
      body: 'Monza : iRacing n’a pas pu filmer la course',
      route: 'analyses',
    });
    expect(runNotice({ races: [], blocked: false })).toBeNull();
    expect(runNotice({ races: [], blocked: true })?.title).toBe('Aucune course analysée');
  });
});

describe('Background', () => {
  let answer: BackgroundView;
  let open: boolean;
  const notices: Notice[] = [];
  const quit = vi.fn();
  const fetched = vi.fn(() => Promise.resolve(new Response(JSON.stringify(answer))));
  let background: Background;

  const next = async (view: BackgroundView) => {
    answer = view;
    await background.refresh();
  };

  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal('fetch', fetched);
    fetched.mockClear();
    quit.mockClear();
    notices.length = 0;
    open = false;
    background = new Background('http://127.0.0.1:1/', { show: () => undefined, notify: (notice) => notices.push(notice), windowOpen: () => open, quit });
  });
  afterEach(() => {
    background.stop();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it('prévient à la fin d’une analyse, une seule fois, jamais pour une ancienne', async () => {
    await next(finished('hier', race('a', 'Spa')));
    expect(notices).toHaveLength(0);
    await next(RUNNING);
    await next(finished('ce soir', race('b', 'Monza')));
    await next(finished('ce soir', race('b', 'Monza')));
    expect(notices.map((notice) => notice.body)).toEqual(['Monza']);
  });

  it('prévient dès que les courses sont prêtes, sans attendre que les plus rapides soient filmés, puis plus rien', async () => {
    const filming = (ended: string, ...races: ReturnType<typeof race>[]): BackgroundView => ({ ...finished(ended, ...races), sim_open: true, running: { track: 'Spa', progress: 0.1, step: { id: 'plus_rapide' } } });
    await next(IDLE);
    await next(RUNNING);
    await next(filming('22 h 40', race('a', 'Spa'), race('b', 'Monza')));
    expect(notices.map((notice) => notice.title)).toEqual(['2 courses prêtes']);
    await next({ ...RUNNING, running: { track: null, progress: 0.02, step: null } }); // entre deux filmages
    await next(filming('22 h 55', race('a', 'Spa'), race('b', 'Monza')));
    await next(finished('23 h 10', race('a', 'Spa'), race('b', 'Monza')));
    expect(notices).toHaveLength(1);
  });

  it('prévient aussi pour une analyse déjà en cours à l’ouverture de l’appli', async () => {
    await next(RUNNING);
    await next(finished('ce soir', race('b', 'Monza')));
    expect(notices).toHaveLength(1);
  });

  it('se quitte quand une course démarre fenêtre fermée, jamais pendant une analyse', async () => {
    await next(RUNNING);
    expect(quit).not.toHaveBeenCalled();
    await next({ ...IDLE, sim_open: true, moving: true });
    expect(quit).not.toHaveBeenCalled();
    await next({ ...IDLE, sim_open: true });
    expect(quit).toHaveBeenCalledTimes(1);
  });

  it('fenêtre ouverte pendant une course : l’appli reste, se tait et demande moins souvent', async () => {
    open = true;
    await next(RUNNING);
    await next({ ...IDLE, sim_open: true });
    expect(quit).not.toHaveBeenCalled();
    expect(background.racing).toBe(true);
    fetched.mockClear();
    await vi.advanceTimersByTimeAsync(50_000);
    expect(fetched).not.toHaveBeenCalled();
    answer = finished('ce soir', race('b', 'Monza'));
    await vi.advanceTimersByTimeAsync(11_000);
    expect(fetched).toHaveBeenCalledTimes(1);
    expect(notices).toHaveLength(1);
  });

  it('un refus d’analyser se lit dans une notification', async () => {
    answer = IDLE;
    fetched.mockImplementationOnce(() => Promise.resolve(new Response(JSON.stringify({ error: 'iRacing est ouvert.' }), { status: 409 })));
    await background.analyse();
    expect(notices).toEqual([{ title: 'L’analyse n’a pas démarré', body: 'iRacing est ouvert.', route: 'analyses' }]);
  });
});

describe('icône', () => {
  const orange = (progress?: number) => {
    const pixels = iconPixels(32, progress === undefined ? {} : { progress });
    let count = 0;
    for (let i = 0; i < pixels.length; i += 4) if (pixels[i] === 0xff && (pixels[i + 3] ?? 0) > 128) count += 1;
    return count;
  };

  it('se remplit avec l’avancement', () => {
    expect(orange()).toBe(0);
    expect(orange(0.25)).toBeGreaterThan(0);
    expect(orange(1)).toBeGreaterThan(3 * orange(0.25));
  });

  it('est un PNG de la taille demandée', () => {
    const png = iconPng(20);
    expect(png.subarray(1, 4).toString()).toBe('PNG');
    expect(png.readUInt32BE(16)).toBe(20);
  });
});

describe('ce qui manque sur le PC', () => {
  it('n’est montré qu’une fois, et un état inconnu ne change rien', () => {
    expect(compareMissing([{ id: 'sound', ok: false }, { id: 'screen', ok: true }], [])).toEqual({ missing: ['sound'], isNew: true });
    expect(compareMissing([{ id: 'sound', ok: false }], ['sound'])).toEqual({ missing: ['sound'], isNew: false });
    expect(compareMissing([{ id: 'sound', ok: null }, { id: 'screen', ok: null }], ['sound'])).toEqual({ missing: ['sound'], isNew: false });
    expect(compareMissing([{ id: 'sound', ok: true }], ['sound'])).toEqual({ missing: [], isNew: false });
  });

  it('reste à montrer tant que la page ne s’est pas ouverte', async () => {
    const folder = await fs.mkdtemp(path.join(os.tmpdir(), 'iretro-pc-'));
    vi.stubGlobal('fetch', () => Promise.resolve(new Response(JSON.stringify({ items: [{ id: 'sound', ok: false }] }))));
    try {
      const show = vi.fn().mockReturnValueOnce(false).mockReturnValue(true);
      for (let launch = 0; launch < 3; launch += 1) await showNewlyMissing('http://127.0.0.1:1/', path.join(folder, 'pc.json'), show);
      expect(show).toHaveBeenCalledTimes(2);
    } finally {
      vi.unstubAllGlobals();
      await fs.rm(folder, { recursive: true });
    }
  });
});
