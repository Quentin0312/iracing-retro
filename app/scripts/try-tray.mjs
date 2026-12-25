// Essai réel de l'appli près de l'horloge, sous Windows (workflow tests.yml, sur l'appli construite, sans l'installer) :
// ce qui manque sur le PC, la fenêtre fermée puis rouverte, la notification de fin d'analyse, et l'appli qui se
// quitte seule quand une course démarre (docs/installation.md, sections 5 et 6). iRacing est remplacé par un
// programme de Windows copié sous le nom du simulateur.
//
//   node scripts/try-tray.mjs <dossier de l'appli dépliée> <dossier des captures>
//
// À ne lancer que sur une machine de CI. Réglages, données et stockage de la fenêtre sont dans un dossier d'essai.
import { execFileSync, spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { _electron as electron } from '@playwright/test';

const [appDir, shots] = process.argv.slice(2).map((folder) => path.resolve(folder));
if (!shots || process.platform !== 'win32' || !process.env['CI']) {
  console.error('À lancer par le workflow tests.yml, sous Windows.');
  process.exit(2);
}

const exe = path.join(appDir, 'iRacingRetro.exe');
const home = fs.mkdtempSync(path.join(process.env['RUNNER_TEMP'], 'essai horloge '));
const [data, iracing, settings, local] = ['iRacingRetro', 'iRacing', 'reglages', 'local'].map((name) => path.join(home, name));
const appIni = path.join(iracing, 'app.ini');
const env = { ...process.env, LOCALAPPDATA: local, IRETRO_CONFIG_DIR: settings, IRETRO_DIR: data, IRETRO_IRACING_DIR: iracing };
for (const folder of [path.join(data, 'lot', 'journal'), iracing, settings, local, shots]) fs.mkdirSync(folder, { recursive: true });
fs.writeFileSync(appIni, '[Misc]\r\nirsdkEnableDisk=0    \t; telemetrie\r\nautre=2\r\n');

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const step = (text) => console.log(`${new Date().toISOString().slice(11, 19)}  ${text}`);
const powershell = (script) => execFileSync('powershell', ['-NoProfile', '-Command', script], { encoding: 'utf8' });

function check(condition, message) {
  if (!condition) throw new Error(`Faux : ${message}`);
  step(`ok : ${message}`);
}

async function until(condition, message, timeoutMs) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    if (await condition()) return step(`ok : ${message}`);
    await sleep(500);
  }
  throw new Error(`${message} : toujours pas après ${timeoutMs / 1000} s`);
}

/** Les processus de l'appli : sa fenêtre et son serveur Python. */
const running = () => powershell(`Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like '${appDir}\\*' } | ForEach-Object { $_.Name }`).split(/\s+/).filter(Boolean);

/** Tout l'écran, barre des tâches comprise. */
function screenshot(name) {
  powershell(`Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $area = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $image = New-Object System.Drawing.Bitmap $area.Width, $area.Height
    [System.Drawing.Graphics]::FromImage($image).CopyFromScreen($area.Location, [System.Drawing.Point]::Empty, $area.Size)
    $image.Save('${path.join(shots, `${name}.png`)}')`);
}

/** Comme la croix de la fenêtre. `page.close()` de Playwright passe à côté : l'appli ne noterait pas où elle en était. */
const closeWindow = () => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].close());

let simulator = null;
const app = await electron.launch({ executablePath: exe, env, timeout: 90_000 });
try {
  // ---------------------------------------------------------------- ce qui manque
  const page = await app.firstWindow({ timeout: 90_000 });
  const missing = page.getByRole('list', { name: 'Ce qui manque sur ce PC' });
  await missing.waitFor({ timeout: 60_000 });
  check(page.url().endsWith('#/reglages'), 'au premier lancement, l’appli s’ouvre sur ce qui manque');
  const { items } = await (await fetch(new URL('api/pc-check', page.url()))).json();
  step(`vu sur ce PC : ${items.map((item) => `${item.id} ${item.ok}`).join(', ')}`);
  await page.screenshot({ path: path.join(shots, '1-ce-qui-manque.png') });
  await missing.getByRole('button', { name: 'Activer' }).click();
  await until(() => fs.readFileSync(appIni, 'utf8').includes('irsdkEnableDisk=1'), 'Activer règle la télémétrie dans app.ini', 15_000);
  check(fs.readFileSync(appIni, 'utf8') === '[Misc]\r\nirsdkEnableDisk=1    \t; telemetrie\r\nautre=2\r\n', 'et rien d’autre n’y change');

  // ---------------------------------------------------------------- fermer, être prévenu, rouvrir
  await app.evaluate(({ Notification }) => {
    globalThis.shownNotices = [];
    const show = Notification.prototype.show;
    Notification.prototype.show = function () {
      const notice = { title: this.title, body: this.body, result: 'demandée' };
      globalThis.shownNotices.push(notice);
      this.on('show', () => (notice.result = 'affichée'));
      this.on('failed', (_event, error) => (notice.result = `refusée par Windows : ${error}`));
      show.call(this);
    };
  });
  const server = new URL('/', page.url());
  await closeWindow();
  await sleep(12_000); // plus d'une question au serveur
  check(running().includes('iRacingRetro.exe'), 'fenêtre fermée, l’appli reste');
  check((await fetch(new URL('api/background', server))).ok, 'et son serveur répond');
  screenshot('2-fenetre-fermee');

  const now = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 19);
  const race = { statut: 'fait', essais: 1, dernier_essai: now, etapes: {} };
  fs.writeFileSync(path.join(data, 'lot', 'etat.json'), JSON.stringify({ format: 'iretro.batch-state', version: '1.0', dernier_lot: now, replays: { 'essai.rpy': race } }));
  fs.writeFileSync(path.join(data, 'lot', 'journal', `${now.slice(0, 10)}_${now.slice(11, 16).replace(':', '')}.log`), '');
  const notices = () => app.evaluate(() => globalThis.shownNotices);
  await until(async () => (await notices()).length === 1, 'la fin d’une analyse se dit, une fois', 30_000);
  await sleep(2000);
  screenshot('3-notification');
  const [notice] = await notices();
  step(`notification « ${notice.title} » (${notice.body}) : ${notice.result}`);
  check(notice.title === 'Course prête', 'elle annonce la course prête');

  const reopened = app.waitForEvent('window', { timeout: 30_000 });
  spawn(exe, [], { env, detached: true, stdio: 'ignore' }).unref();
  const again = await reopened;
  await again.getByRole('heading', { name: 'Réglages' }).waitFor({ timeout: 30_000 });
  check(true, 'relancer l’appli rouvre la fenêtre sur la même page');

  // ---------------------------------------------------------------- une course démarre
  const fake = path.join(home, 'iRacingSim64DX11.exe');
  fs.copyFileSync(path.join(process.env['SystemRoot'], 'System32', 'PING.EXE'), fake);
  simulator = spawn(fake, ['-n', '300', '127.0.0.1'], { stdio: 'ignore' });
  await sleep(12_000);
  check(!again.isClosed(), 'une course démarre fenêtre ouverte : elle n’est pas fermée');
  await closeWindow();
  await until(() => running().length === 0, 'fenêtre fermée pendant la course, l’appli et son serveur se quittent', 30_000);
} finally {
  simulator?.kill();
  if (running().length > 0) await app.close().catch(() => undefined);
}
