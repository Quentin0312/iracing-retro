// L'appli près de l'horloge, sans rien d'affiché ici (tray.ts dessine) : où en est l'analyse, quand prévenir,
// quand se quitter. Tout vient du serveur (GET /api/background) ; ce fichier ne juge que ce qui se montre.
// Conception : docs/installation.md, section 5.

import { REASONS, STEPS, trackName } from './texts.js';

/** Ce que l'on lit de la vue du serveur (docs/schemas/background-view.schema.json). */
export interface BackgroundView {
  sim_open: boolean;
  moving: boolean;
  running: { track: string | null; progress: number; step?: { id: string } | null; stopping?: boolean } | null;
  waiting: number;
  can_run: boolean;
  last_run: { started: string; ended: string; blocked: boolean; races: { id: string; track: string | null; ready: boolean; reason: string | null }[] } | null;
}

/** Une notification de Windows, et la page qu'ouvre un clic. */
export interface Notice {
  title: string;
  body: string;
  route: string;
}

const APP_NAME = 'Rétro iRacing';

/** Au survol de l'icône : « Oulton Park », puis « Filmage dans iRacing, 45 % ». */
export function tooltip(view: BackgroundView | null): string {
  if (!view?.running) return APP_NAME;
  const { track, progress, step, stopping } = view.running;
  if (stopping) return `${trackName(track)}\nArrêt en cours`;
  const name = step ? STEPS[step.id] : undefined;
  return `${trackName(track)}\n${name ? `${name}, ` : ''}${Math.round(progress * 100)}\u00a0%`;
}

/** Ce que dit la notification à la fin d'une analyse ; null si rien n'attendait ou si l'arrêt a été demandé. */
export function runNotice({ races, blocked }: Pick<NonNullable<BackgroundView['last_run']>, 'races' | 'blocked'>): Notice | null {
  if (blocked) return { title: 'Aucune course analysée', body: 'Écran virtuel absent ou disque plein', route: 'reglages' };
  const ready = races.filter((race) => race.ready);
  const failed = races.filter((race) => !race.ready);
  const [first] = ready;
  const [broken] = failed;
  if (broken) {
    const title = [
      ready.length > 0 ? `${ready.length} ${ready.length > 1 ? 'courses prêtes' : 'course prête'}` : '',
      `${failed.length} ${failed.length > 1 ? 'échecs' : 'échec'}`,
    ];
    return { title: title.filter(Boolean).join(', '), body: `${trackName(broken.track)} : ${REASONS[broken.reason ?? 'unknown'] ?? REASONS['unknown'] ?? ''}`, route: 'analyses' };
  }
  if (!first) return null;
  const body = [...new Set(ready.map((race) => trackName(race.track)))].join(', ');
  return ready.length > 1
    ? { title: `${ready.length} courses prêtes`, body, route: 'courses' }
    : { title: 'Course prête', body, route: `course/${encodeURIComponent(first.id)}` };
}

export interface BackgroundHooks {
  show: (view: BackgroundView) => void;
  notify: (notice: Notice) => void;
  windowOpen: () => boolean;
  /** Une course démarre, fenêtre fermée : rien de l'appli ne doit tourner pendant qu'on roule. */
  quit: () => void;
}

const REFRESH_MS = 10_000;
/** Pendant une course, fenêtre laissée ouverte : juste de quoi voir qu'elle est finie. */
const RACING_REFRESH_MS = 60_000;
const VIEW_TIMEOUT_MS = 8000;
/** Le serveur attend que l'analyse ait démarré (10 s au plus) avant de répondre. */
const RUN_TIMEOUT_MS = 30_000;

export class Background {
  private view: BackgroundView | null = null;
  /** L'analyse dont le résultat est déjà connu (l’heure de sa fin) ; undefined tant qu'aucune réponse n'est venue. */
  private known: string | null | undefined;
  /** L'analyse dont les courses étaient prêtes avant sa fin (l’heure de son début) : sa fin n'apprend plus rien. */
  private told: string | null = null;
  private timer: NodeJS.Timeout | null = null;
  private stopped = false;
  private asking: Promise<void> | null = null;

  constructor(
    private readonly url: string,
    private readonly hooks: BackgroundHooks,
  ) {}

  /** iRacing est ouvert sans qu'une analyse s'en serve : une course. */
  get racing(): boolean {
    return this.view !== null && this.view.sim_open && !this.view.running;
  }

  /** Vrai une fois la première réponse du serveur reçue : avant, on ne sait pas si une course est en cours. */
  get ready(): boolean {
    return this.view !== null;
  }

  /** Finit avec la première réponse (ou son échec). */
  start(): Promise<void> {
    return this.refresh();
  }

  stop(): void {
    this.stopped = true;
    if (this.timer) clearTimeout(this.timer);
  }

  /** Relit l'état et met tout à jour ; une demande déjà partie n'est pas doublée, mais relit ensuite. */
  async refresh(): Promise<void> {
    if (this.asking) {
      await this.asking;
      if (this.asking) return this.asking;
    }
    this.asking = this.ask();
    try {
      await this.asking;
    } finally {
      this.asking = null;
    }
  }

  private async ask(): Promise<void> {
    if (this.stopped) return;
    if (this.timer) clearTimeout(this.timer);
    try {
      const response = await fetch(new URL('api/background', this.url), { signal: AbortSignal.timeout(VIEW_TIMEOUT_MS) });
      if (response.ok) this.receive((await response.json()) as BackgroundView);
    } catch {
      // Serveur occupé un instant : l'icône garde son état, on redemande.
    }
    if (this.stopped) return;
    this.timer = setTimeout(() => void this.refresh(), this.racing ? RACING_REFRESH_MS : REFRESH_MS);
  }

  private receive(view: BackgroundView): void {
    if (this.stopped) return;
    this.view = view;
    if (this.racing && !view.moving && !this.hooks.windowOpen()) {
      this.hooks.quit();
      return;
    }
    this.hooks.show(view);
    if (this.racing) return; // la vue ne dit alors rien de la dernière analyse, et rien ne s'affiche en course
    const last = view.last_run;
    if (view.running && !last) {
      this.known ??= null; // elle tournait déjà à l'ouverture de l'appli : sa fin est une nouvelle
      return;
    }
    const isNew = this.known !== undefined && last !== null && last.ended !== this.known && last.started !== this.told;
    this.known = last?.ended ?? null;
    if (view.running && last) this.told = last.started; // il ne reste que les plus rapides à filmer
    const notice = isNew ? runNotice(last) : null;
    if (notice) this.hooks.notify(notice);
  }

  /** « Analyser maintenant » du menu : tout ce qui attend. Un refus (iRacing ouvert…) se lit dans une notification. */
  async analyse(): Promise<void> {
    let refusal: string | null = null;
    try {
      const response = await fetch(new URL('api/analyses/run', this.url), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ shutdown: false }),
        signal: AbortSignal.timeout(RUN_TIMEOUT_MS),
      });
      if (!response.ok) refusal = ((await response.json().catch(() => null)) as { error?: string } | null)?.error ?? '';
    } catch {
      refusal = '';
    }
    if (refusal !== null) this.hooks.notify({ title: 'L’analyse n’a pas démarré', body: refusal, route: 'analyses' });
    await this.refresh();
  }
}
