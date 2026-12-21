// Fenêtre Electron de l'appli : elle ne fait qu'afficher l'interface web (dist/ ou le serveur Vite en dev).
// Aucune logique métier ici : les données viennent du serveur Python local (iretro), par HTTP.
import path from 'node:path';
import { app, BrowserWindow, shell } from 'electron';

const devUrl = process.env['IRETRO_APP_DEV_URL'];

function createWindow(): void {
  const window = new BrowserWindow({
    width: 1280,
    height: 1024,
    minWidth: 1024,
    minHeight: 720,
    show: false, // affichée seulement une fois prête : pas de fenêtre blanche
    backgroundColor: '#0e1116', // = --color-bg (src/design/tokens.css), avant le chargement du CSS
    autoHideMenuBar: true,
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  window.once('ready-to-show', () => window.show());

  // Un lien externe s'ouvre dans le navigateur, jamais dans la fenêtre de l'appli.
  window.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://')) void shell.openExternal(url);
    return { action: 'deny' };
  });

  // Un lien ordinaire vers un site ne remplace jamais l'interface : il part dans le navigateur.
  window.webContents.on('will-navigate', (event, url) => {
    if (url === window.webContents.getURL().split('#')[0] || (devUrl && url.startsWith(devUrl))) return;
    if (url.startsWith('file://')) return;
    event.preventDefault();
    if (url.startsWith('https://')) void shell.openExternal(url);
  });

  if (devUrl) void window.loadURL(devUrl);
  else void window.loadFile(path.join(import.meta.dirname, '..', 'dist', 'index.html'));
}

void app.whenReady().then(() => {
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
