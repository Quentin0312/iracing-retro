// L'icône près de l'horloge et les notifications de Windows : seulement l'affichage. Ce qui s'y montre, et quand,
// se décide dans background.ts ; le dessin est dans icon.ts.
import { Menu, nativeImage, nativeTheme, Notification, Tray, type NativeImage } from 'electron';
import { tooltip, type BackgroundView, type Notice } from './background.js';
import { iconPng, type IconOptions } from './icon.js';

export interface TrayActions {
  open: (route?: string) => void;
  analyse: () => void;
  quit: () => void;
}

/** Une image par mise à l'échelle de Windows (100 à 200 %) : jamais d'icône floue. */
function icon(options: IconOptions): NativeImage {
  const image = nativeImage.createEmpty();
  for (const scaleFactor of [1, 1.25, 1.5, 1.75, 2]) {
    const size = 16 * scaleFactor;
    image.addRepresentation({ scaleFactor, width: size, height: size, buffer: iconPng(size, options) });
  }
  return image;
}

/** L'anneau avance par vingtièmes : plus fin ne se voit pas à cette taille. */
const STEPS_PER_TURN = 20;

export class TrayIcon {
  private readonly tray: Tray;
  private view: BackgroundView | null = null;
  private drawn = '';
  private canAnalyse: boolean | null = null;
  /** Gardées tant qu'elles sont affichées : sinon leur clic se perd avec elles. */
  private readonly notices = new Set<Notification>();

  constructor(private readonly actions: TrayActions) {
    this.tray = new Tray(icon({ lightTaskbar: !nativeTheme.shouldUseDarkColorsForSystemIntegratedUI }));
    this.tray.on('click', () => this.actions.open());
    nativeTheme.on('updated', () => this.draw());
    this.draw();
  }

  show(view: BackgroundView): void {
    this.view = view;
    this.draw();
  }

  private draw(): void {
    this.tray.setToolTip(tooltip(this.view));
    const running = this.view?.running;
    const lightTaskbar = !nativeTheme.shouldUseDarkColorsForSystemIntegratedUI;
    const progress = running ? Math.max(1, Math.round(running.progress * STEPS_PER_TURN)) / STEPS_PER_TURN : undefined;
    const drawn = `${String(progress)} ${String(lightTaskbar)}`;
    if (drawn !== this.drawn) {
      this.drawn = drawn;
      this.tray.setImage(icon({ lightTaskbar, ...(progress === undefined ? {} : { progress }) }));
    }
    const canAnalyse = this.view !== null && this.view.can_run && !running && this.view.waiting > 0;
    if (canAnalyse === this.canAnalyse) return; // refaire le menu le fermerait sous la souris
    this.canAnalyse = canAnalyse;
    this.tray.setContextMenu(
      Menu.buildFromTemplate([
        { label: 'Ouvrir', click: () => this.actions.open() },
        { label: 'Analyser maintenant', enabled: canAnalyse, click: () => this.actions.analyse() },
        { type: 'separator' },
        { label: 'Quitter', click: () => this.actions.quit() },
      ]),
    );
  }

  notify({ title, body, route }: Notice): void {
    const notice = new Notification({ title, body, silent: true });
    this.notices.add(notice);
    notice.on('click', () => {
      this.notices.delete(notice);
      this.actions.open(route);
    });
    notice.on('failed', () => this.notices.delete(notice));
    notice.show();
  }
}
