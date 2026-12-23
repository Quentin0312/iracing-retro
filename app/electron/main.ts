// Fenêtre Electron de l'appli : elle démarre le serveur Python local, affiche l'interface qu'il sert,
// et l'arrête à la fermeture. Aucune logique métier ici : les données viennent du serveur (iretro),
// par HTTP. Conception : docs/installation.md, section 2.
import path from 'node:path';
import { app, BrowserWindow, dialog, ipcMain, shell, type IpcMainInvokeEvent } from 'electron';
import { locateServer, startServer, stopServer, stopServerAndWait, type RunningServer } from './server.js';
import { Updates } from './updates.js';

// En développement avec Vite (npm run dev), le serveur est lancé à part et Vite lui relaie les données.
const devUrl = process.env['IRETRO_APP_DEV_URL'];
let server: RunningServer | null = null;
let quitting = false;
const updates = new Updates(app.getVersion());

// Le cache de la fenêtre (stockage local de l'interface) va dans %LOCALAPPDATA%\iRacingRetro\electron :
// pas dans %APPDATA%\iRacingRetro, qui porte les réglages de Quentin (config.toml) et rien d'autre.
const localAppData = process.env['LOCALAPPDATA'];
if (localAppData) app.setPath('userData', path.join(localAppData, 'iRacingRetro', 'electron'));

function createWindow(url: string): BrowserWindow {
  const window = new BrowserWindow({
    width: 1280,
    height: 1024,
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
  window.once('ready-to-show', () => window.show());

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

  void window.loadURL(url);
  return window;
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
  createWindow(server.ready.url);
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
    const [window] = BrowserWindow.getAllWindows();
    if (window) {
      if (window.isMinimized()) window.restore();
      window.focus();
    }
  });

  void app.whenReady().then(async () => {
    await launch();
    if (app.isPackaged) updates.start(); // depuis le dépôt, pas de release à suivre
  });

  app.on('browser-window-focus', () => updates.checkOnFocus());

  app.on('window-all-closed', () => app.quit());

  // Le serveur s'arrête avec l'appli (et de lui-même si elle plante : option --parent).
  // Une analyse lancée depuis l'appli continue : elle a son propre groupe de processus.
  app.on('before-quit', () => {
    quitting = true;
    stopServer(server);
  });
}
