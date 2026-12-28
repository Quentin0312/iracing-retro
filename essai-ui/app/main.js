// Une fausse application iRacing, en Electron comme la vraie (essai provisoire, voir essai-ui/essai.py).
const { app, BrowserWindow, ipcMain } = require('electron');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const cfg = JSON.parse(fs.readFileSync(path.join(__dirname, 'essai.json'), 'utf8'));
const t0 = Date.now();
app.setPath('userData', cfg.userData);
// `tray` : elle tourne sans fenêtre, et en montre une quand on la démarre de nouveau.
const first = app.requestSingleInstanceLock();
const shown = cfg.tray ? new Promise((done) => { app.on('second-instance', done); }) : Promise.resolve();
if (!first) app.quit();
else Promise.all([app.whenReady(), shown]).then(() => {
  const win = new BrowserWindow({
    width: 1280, height: 720, title: 'iRacing', webPreferences: { nodeIntegration: true, contextIsolation: false },
  });
  win.loadFile(path.join(__dirname, cfg.page), { query: cfg.query });
  // Ce que la page sait d'elle-même : visible ou cachée (fenêtre couverte, écran éteint, session verrouillée).
  ipcMain.on('seen', (_event, state) => fs.appendFileSync(`${cfg.log}.vue`, `${((Date.now() - t0) / 1000).toFixed(1)} ${state}\n`));
  win.webContents.on('did-finish-load', () => win.webContents.executeJavaScript(`{
    const tell = () => require('electron').ipcRenderer.send('seen', document.visibilityState);
    document.addEventListener('visibilitychange', tell); tell(); }`));
  ipcMain.on('launch', (_event, mode) => {
    fs.appendFileSync(cfg.log, `${mode}\n`);
    const game = spawn(cfg.launcher, ['-c', cfg.launcherScript, '-ui_port=52341', `-display_mode=${mode}`],
      { env: { ...process.env, ...cfg.env }, windowsHide: true });
    win.webContents.send('sim', true);
    game.on('exit', () => win.isDestroyed() || win.webContents.send('sim', false));
  });
});
app.on('window-all-closed', () => app.quit());
