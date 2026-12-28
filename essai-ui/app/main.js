// Une fausse application iRacing, en Electron comme la vraie (essai provisoire, voir essai-ui/essai.py).
const { app, BrowserWindow, ipcMain } = require('electron');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const cfg = JSON.parse(fs.readFileSync(path.join(__dirname, 'essai.json'), 'utf8'));
app.setPath('userData', cfg.userData);
app.whenReady().then(() => {
  const win = new BrowserWindow({
    width: 1280, height: 720, title: 'iRacing', webPreferences: { nodeIntegration: true, contextIsolation: false },
  });
  win.loadFile(path.join(__dirname, cfg.page), { query: cfg.query });
  ipcMain.on('launch', (_event, mode) => {
    fs.appendFileSync(cfg.log, `${mode}\n`);
    const game = spawn(cfg.launcher, ['-c', cfg.launcherScript, '-ui_port=52341', `-display_mode=${mode}`],
      { env: { ...process.env, ...cfg.env }, windowsHide: true });
    win.webContents.send('sim', true);
    game.on('exit', () => win.isDestroyed() || win.webContents.send('sim', false));
  });
});
app.on('window-all-closed', () => app.quit());
