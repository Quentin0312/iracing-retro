// Essai réel de l'appli installée, sous Windows (workflow essai-mise-a-jour.yml) : installe la version
// précédente, clique sur « Mettre à jour », et vérifie que la nouvelle s'ouvre seule avec mes réglages et mes
// courses ; puis la désinstalle sans toucher aux données. C'est le chemin que suit le PC de Quentin à chaque
// version, et le seul que les autres tests ne couvrent pas.
//
//   node scripts/try-update.mjs <installateur de la version précédente> <version précédente> <dernière version> <dossier des captures>
//
// À ne lancer que sur une machine de CI : il installe et désinstalle l'appli de la session Windows.
import { execFileSync, spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { _electron as electron } from '@playwright/test';

const [setup, previous, latest, shots] = process.argv.slice(2);
if (!shots || process.platform !== 'win32' || !process.env['CI']) {
  console.error('À lancer par le workflow essai-mise-a-jour.yml, sous Windows.');
  process.exit(2);
}

const { LOCALAPPDATA, APPDATA, RUNNER_TEMP } = process.env;
const installDir = path.join(LOCALAPPDATA, 'Programs', 'iretro-app'); // le « name » de package.json : electron-builder n'y met pas productName pour un utilisateur seul
const exe = path.join(installDir, 'iRacingRetro.exe');
const buildFile = path.join(installDir, 'resources', 'runtime', 'code', 'build.json');
const settings = path.join(APPDATA, 'iRacingRetro', 'config.toml');
const data = path.join(RUNNER_TEMP, 'données de course', 'iRacingRetro'); // un accent et une espace, comme un vrai dossier
const DOWNLOAD_MS = 5 * 60_000;
const INSTALL_MS = 3 * 60_000;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const step = (text) => console.log(`${new Date().toISOString().slice(11, 19)}  ${text}`);

function check(condition, message) {
  if (!condition) throw new Error(message);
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

/** Les processus lancés depuis le dossier d'installation (la fenêtre et son serveur Python). */
function running() {
  const script = `Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like '${installDir}\\*' } | ForEach-Object { $_.Name }`;
  return execFileSync('powershell', ['-NoProfile', '-Command', script], { encoding: 'utf8' }).split(/\s+/).filter(Boolean);
}

const installedVersion = () => {
  try {
    return JSON.parse(fs.readFileSync(buildFile, 'utf8')).version;
  } catch {
    return null; // l'installateur est en train de remplacer les fichiers
  }
};

async function served() {
  try {
    const response = await fetch('http://127.0.0.1:8765/api/races', { signal: AbortSignal.timeout(2000) });
    return response.ok ? (await response.json()).courses.map((race) => race.id) : null;
  } catch {
    return null;
  }
}

/** Ouvre l'appli installée et attend sa version dans la barre du haut. */
async function open(version, name) {
  const app = await electron.launch({ executablePath: exe, timeout: 90_000 });
  const page = await app.firstWindow({ timeout: 90_000 });
  await page.getByText(`Version ${version}`).waitFor({ timeout: 60_000 });
  // Sur un Windows neuf, il manque de quoi analyser : l'appli s'ouvre alors sur Réglages (electron/pcCheck.ts).
  await page.getByRole('navigation').getByText('Mes courses', { exact: true }).click();
  await page.getByRole('article').first().waitFor({ timeout: 30_000 });
  await page.screenshot({ path: path.join(shots, `${name}.png`) });
  step(`ok : l'appli s'ouvre en version ${version}, avec ma course`);
  return { app, page };
}

function keptMyFiles() {
  check(fs.readFileSync(settings, 'utf8') === settingsText, 'mes réglages sont intacts');
  check(fs.readFileSync(path.join(data, 'courses', 'index.json'), 'utf8') === indexText, 'mes données sont intactes');
}

// ---------------------------------------------------------------- une course, des réglages
const settingsText = `# réglages d'essai\n[dossiers]\nsorties = '${data}'\n`;
const indexText = fs.readFileSync(new URL('../tests/visual/fixtures/courses.json', import.meta.url), 'utf8');
fs.mkdirSync(path.join(data, 'courses'), { recursive: true });
fs.mkdirSync(path.dirname(settings), { recursive: true });
fs.mkdirSync(shots, { recursive: true });
fs.writeFileSync(path.join(data, 'courses', 'index.json'), indexText);
fs.writeFileSync(settings, settingsText);

// ---------------------------------------------------------------- installation
step(`installation de ${previous}`);
check(spawnSync(setup, ['/S'], { timeout: INSTALL_MS }).status === 0, `l'installateur ${previous} se termine bien`);
check(installedVersion() === previous, `la version ${previous} est en place`);
const shortcut = path.join(APPDATA, 'Microsoft', 'Windows', 'Start Menu', 'Programs', 'iRacingRetro.lnk');
check(fs.existsSync(shortcut), 'le raccourci du menu Démarrer existe');

// ---------------------------------------------------------------- mise à jour, comme Quentin la fait
const { page } = await open(previous, '1-avant');
const button = page.getByRole('button', { name: `Mettre à jour vers ${latest}` });
await button.waitFor({ timeout: DOWNLOAD_MS });
await page.screenshot({ path: path.join(shots, '2-prete.png') });
step(`ok : ${latest} est téléchargée, le bouton la propose`);
const clicked = Date.now();
await button.click();
await until(() => installedVersion() === latest, `la version ${latest} remplace ${previous}`, INSTALL_MS);
await until(async () => (await served()) !== null, `l'appli se rouvre seule et répond (${Math.round((Date.now() - clicked) / 1000)} s jusqu'à l'installation)`, 90_000);
step(`mise à jour faite en ${Math.round((Date.now() - clicked) / 1000)} s`);
check((await served()).length === JSON.parse(indexText).courses.length, 'elle retrouve mes courses');
check(running().includes('iRacingRetro.exe'), 'sa fenêtre tourne');
keptMyFiles();

// ---------------------------------------------------------------- fermeture, réouverture
// Fenêtre fermée, l'appli reste près de l'horloge et se quitte quand une course démarre : un programme de Windows
// joue le simulateur. Les versions d'avant se quittent dès la fermeture.
spawnSync('taskkill', ['/IM', 'iRacingRetro.exe']); // sans /F : la fermeture normale de la fenêtre
const simulator = path.join(RUNNER_TEMP, 'iRacingSim64DX11.exe');
fs.copyFileSync(path.join(process.env['SystemRoot'], 'System32', 'PING.EXE'), simulator);
const race = spawn(simulator, ['-n', '300', '127.0.0.1'], { stdio: 'ignore' });
await until(() => running().length === 0, 'fermée puis une course qui démarre : elle ne laisse rien tourner', 45_000);
race.kill();
const after = await open(latest, '3-apres');
await sleep(5000); // le temps de la recherche d'une version au démarrage
check((await after.page.getByText('Mise à jour échouée').count()) === 0, 'elle cherche la version suivante sans échec');
await after.app.close();
await until(() => running().length === 0, 'refermée, elle ne laisse rien tourner', 30_000);

// ---------------------------------------------------------------- désinstallation
spawnSync(path.join(installDir, 'Uninstall iRacingRetro.exe'), ['/S']);
await until(() => !fs.existsSync(exe), 'elle se désinstalle', INSTALL_MS);
keptMyFiles();
