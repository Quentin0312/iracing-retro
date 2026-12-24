// Fenêtre Electron de l'appli : elle démarre le serveur Python local, affiche l'interface qu'il sert,
// et l'arrête à la fermeture. Aucune logique métier ici : les données viennent du serveur (iretro),
// par HTTP. Conception : docs/installation.md, section 2.
import path from 'node:path';
import { app, BrowserWindow, dialog, ipcMain, screen, shell, type IpcMainInvokeEvent, type Rectangle } from 'electron';
import { Background } from './background.js';
import { showNewlyMissing } from './pcCheck.js';
import { locateServer, startServer, stopServer, stopServerAndWait, type RunningServer } from './server.js';
import { TrayIcon } from './tray.js';
import { Updates } from './updates.js';

// En développement avec Vite (npm run dev), le serveur est lancé à part et Vite lui relaie les données.
const devUrl = process.env['IRETRO_APP_DEV_URL'];
let server: RunningServer | null = null;
let quitting = false;
const updates = new Updates(app.getVersion());
// Fenêtre fermée, l'appli reste près de l'horloge (Windows, docs/installation.md, section 5).
let background: Background | null = null;
/** Où et comment rouvrir la fenêtre : la page, la place et la taille qu'elle avait en se fermant. */
let lastWindow: { url: string; bounds: Rectangle; maximized: boolean } | null = null;

// Le nom sous lequel Windows range les notifications de l'appli : celui du raccourci posé par l'installateur
// (appId de electron-builder.yml).
app.setAppUserModelId('io.github.quentin0312.iracingretro');

// Le cache de la fenêtre (stockage local de l'interface) va dans %LOCALAPPDATA%\iRacingRetro\electron :
// pas dans %APPDATA%\iRacingRetro, qui porte les réglages de Quentin (config.toml) et rien d'autre.
const localAppData = process.env['LOCALAPPDATA'];
if (localAppData) app.setPath('userData', path.join(localAppData, 'iRacingRetro', 'electron'));

/** La place d'avant, si un écran la montre encore (débranché entre-temps, la fenêtre s'ouvrirait hors de vue). */
function lastBounds(): Partial<Rectangle> {
  if (!lastWindow) return {};
  const { x, y, width, height } = lastWindow.bounds;
  const visible = screen.getAllDisplays().some(({ workArea: area }) => {
    const shownWidth = Math.min(x + width, area.x + area.width) - Math.max(x, area.x);
    return shownWidth >= 100 && y >= area.y - 10 && y < area.y + area.height - 50; // de quoi attraper sa barre de titre
  });
  return visible ? lastWindow.bounds : { width, height };
}

function createWindow(url: string, page = url): BrowserWindow {
  const window = new BrowserWindow({
    width: 1280,
    height: 1024,
    ...lastBounds(),
    minWidth: 1024,
    minHeight: 720,
    show: false, // affichée seulement une fois prête : pas de fenêtre blanche
    backgroundColor: '#0e1116', // = --color-bg (src/design/tokens.css), avant le chargement du CSS
    autoHideMenuBar: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      preload: path.join(import.meta.dirname, 'preload.cjs'),
    },
  });
  window.once('ready-to-show', () => {
    if (lastWindow?.maximized) window.maximize();
    window.show();
  });
  window.on('close', () => {
    lastWindow = { url: window.webContents.getURL(), bounds: window.getNormalBounds(), maximized: window.isMaximized() };
  });

  // Un lien externe s'ouvre dans le navigateur, jamais dans la fenêtre de l'appli.
  window.webContents.setWindowOpenHandler(({ url: target }) => {
    if (target.startsWith('https://')) void shell.openExternal(target);
    return { action: 'deny' };
  });

  // Un lien ordinaire vers un site ne remplace jamais l'interface : il part dans le navigateur.
  window.webContents.on('will-navigate', (event, target) => {
    if (target.startsWith(url)) return;
    event.preventDefault();
    if (target.startsWith('https://')) void shell.openExternal(target);
  });

  void window.loadURL(page);
  return window;
}

/** Montre la fenêtre, sur une page de l'appli si `route` est donné (« analyses ») ; la rouvre si elle est fermée. */
function openWindow(route?: string): void {
  if (!server || quitting) return;
  const base = server.ready.url;
  const target = route === undefined ? undefined : `${base}#/${route}`;
  const [window] = BrowserWindow.getAllWindows();
  if (!window) {
    createWindow(base, target ?? lastWindow?.url);
    return;
  }
  if (target) void window.loadURL(target);
  if (window.isMinimized()) window.restore();
  window.show();
  window.focus();
}

/** L'icône près de l'horloge et ce qui la tient à jour. */
function startBackground(running: RunningServer): Promise<void> {
  const tray = new TrayIcon({ open: openWindow, analyse: () => void background?.analyse(), quit: () => app.quit() });
  background = new Background(running.ready.url, {
    show: (view) => tray.show(view),
    notify: (notice) => tray.notify(notice),
    windowOpen: () => BrowserWindow.getAllWindows().length > 0,
    quit: () => app.quit(),
  });
  updates.paused = () => background !== null && (!background.ready || background.racing);
  return background.start();
}

/** Il manque sur le PC quelque chose de nouveau pour analyser : la page Réglages le montre, si aucune autre n'a été ouverte. */
async function showMissing(window: BrowserWindow, url: string): Promise<void> {
  await showNewlyMissing(url, path.join(app.getPath('userData'), 'pc.json'), () => {
    if (window.isDestroyed() || new URL(window.webContents.getURL()).hash !== '') return false;
    openWindow('reglages');
    return true;
  });
}

async function launch(): Promise<void> {
  if (devUrl) {
    createWindow(devUrl);
    return;
  }
  const location = locateServer({
    packaged: app.isPackaged,
    resourcesPath: process.resourcesPath,
    repoDir: path.join(import.meta.dirname, '..', '..'),
    platform: process.platform,
    env: process.env,
  });
  try {
    server = await startServer(location, process.pid);
  } catch (error) {
    dialog.showErrorBox(
      "L'appli n'a pas pu démarrer",
      `${error instanceof Error ? error.message : String(error)}\n\nLes messages du serveur sont dans iRacingRetro\\logs\\serveur.log.`,
    );
    app.quit();
    return;
  }
  // Le serveur ne s'arrête qu'avec la fenêtre : s'il tombe avant, l'appli le dit et se ferme.
  server.process.once('exit', (code) => {
    if (quitting) return;
    dialog.showErrorBox("Le serveur de l'appli s'est arrêté", `Code ${code ?? 'inconnu'}. Voir iRacingRetro\\logs\\serveur.log, puis relancer l'appli.`);
    app.quit();
  });
  const { url } = server.ready;
  const window = createWindow(url);
  if (process.platform !== 'win32') return;
  window.webContents.once('did-finish-load', () => void showMissing(window, url));
  await startBackground(server); // savoir s'il y a une course avant de chercher une mise à jour
}

// Mises à jour (docs/installation.md, section 4) : l'interface lit l'état et demande l'installation.
// Seule la page de l'appli (servie par son serveur, ou Vite en développement) peut les demander.
function fromApp(event: IpcMainInvokeEvent): boolean {
  const origin = server?.ready.url ?? devUrl;
  return origin !== undefined && (event.senderFrame?.url ?? '').startsWith(origin);
}

ipcMain.handle('updates:state', (event) => {
  if (!fromApp(event)) throw new Error('refusé');
  return updates.current;
});
ipcMain.handle('updates:install', (event) => {
  if (!fromApp(event)) throw new Error('refusé');
  if (!server) return 'server-unreachable';
  const running = server;
  return updates.install(running.ready.url, {
    beforeInstall: async () => {
      quitting = true;
      await stopServerAndWait(running);
    },
    onFailed: (message) => {
      dialog.showErrorBox("La mise à jour n'a pas pu s'installer", `${message}\n\nL'appli redémarre sur la version actuelle.`);
      app.relaunch();
      app.exit(0);
    },
  });
});

// Page Réglages : la fenêtre de Windows pour choisir un dossier ou un programme. Elle ne fait que rendre
// le chemin choisi ; c'est le serveur qui le vérifie et l'enregistre.
ipcMain.handle('paths:choose', async (event, kind: unknown, current: unknown) => {
  const window = BrowserWindow.fromWebContents(event.sender);
  if (!fromApp(event) || !window) throw new Error('refusé');
  const result = await dialog.showOpenDialog(window, {
    properties: kind === 'file' ? ['openFile'] : ['openDirectory', 'createDirectory'],
    ...(kind === 'file' ? { filters: [{ name: 'Programmes', extensions: ['exe'] }] } : {}),
    ...(typeof current === 'string' ? { defaultPath: current } : {}),
  });
  return result.canceled ? null : (result.filePaths[0] ?? null);
});

updates.onChange((state) => {
  for (const window of BrowserWindow.getAllWindows()) window.webContents.send('updates:changed', state);
});

// Une seule appli à la fois : un deuxième lancement ramène la fenêtre déjà ouverte.
if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    openWindow();
  });

  void app.whenReady().then(async () => {
    await launch();
    if (app.isPackaged) updates.start(); // depuis le dépôt, pas de release à suivre
  });

  app.on('browser-window-focus', () => updates.checkOnFocus());

  // Avec l'icône près de l'horloge, l'appli reste là, sauf pendant une course : elle se quitte alors tout de suite.
  app.on('window-all-closed', () => {
    if (background && !quitting) void background.refresh();
    else app.quit();
  });

  // Le serveur s'arrête avec l'appli (et de lui-même si elle plante : option --parent).
  // Une analyse lancée depuis l'appli continue : elle a son propre groupe de processus.
  app.on('before-quit', () => {
    quitting = true;
    background?.stop();
    stopServer(server);
  });
}
