// Le serveur Python local (python -m iretro.server), démarré et arrêté par la fenêtre de l'appli.
// Conception : docs/installation.md, section 2. Ce fichier ne fait que lancer, attendre et arrêter ;
// les données restent servies par Python.
import { spawn, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

/** Où trouver Python et le paquet iretro. */
export interface ServerLocation {
  python: string;
  /** Dossier qui contient le paquet iretro : dossier de travail du serveur. */
  codeDir: string;
}

/** La ligne JSON que le serveur écrit une fois à l'écoute (--pret-json). */
export interface ReadyInfo {
  port: number;
  url: string;
  version: string | null;
}

/**
 * Appli installée : resources/runtime/{python,code}, posés par l'installateur (installer/build_runtime.py).
 * Depuis le dépôt : IRETRO_PYTHON, sinon le .venv du dépôt, sinon le Python du PATH.
 */
export function locateServer(options: {
  packaged: boolean;
  resourcesPath: string;
  repoDir: string;
  platform: NodeJS.Platform;
  env: NodeJS.ProcessEnv;
  exists?: (file: string) => boolean;
}): ServerLocation {
  const exists = options.exists ?? fs.existsSync;
  const win = options.platform === 'win32';
  if (options.packaged) {
    const runtime = path.join(options.resourcesPath, 'runtime');
    return { python: path.join(runtime, 'python', win ? 'python.exe' : 'bin/python3'), codeDir: path.join(runtime, 'code') };
  }
  const venv = path.join(options.repoDir, '.venv', win ? 'Scripts/python.exe' : 'bin/python');
  const python = options.env['IRETRO_PYTHON'] ?? (exists(venv) ? venv : win ? 'python' : 'python3');
  return { python, codeDir: options.repoDir };
}

/** Arguments du serveur : port des réglages ou un libre, ligne prête, arrêt avec la fenêtre, journal. */
export function serverArgs(parentPid: number): string[] {
  return ['-u', '-m', 'iretro.server', '--port-libre', '--pret-json', '--parent', String(parentPid), '--journal'];
}

/** La ligne prête, ou null pour toute autre ligne. */
export function parseReadyLine(line: string): ReadyInfo | null {
  let doc: unknown;
  try {
    doc = JSON.parse(line.trim());
  } catch {
    return null;
  }
  if (typeof doc !== 'object' || doc === null) return null;
  const { ready, port, url, version } = doc as Record<string, unknown>;
  if (ready !== true || typeof port !== 'number' || typeof url !== 'string') return null;
  return { port, url, version: typeof version === 'string' ? version : null };
}

export class ServerError extends Error {}

/** Le serveur qui tourne, et sa ligne prête. */
export interface RunningServer {
  process: ChildProcess;
  ready: ReadyInfo;
}

const START_TIMEOUT_MS = 60_000; // premier lancement : antivirus, disque froid

/** Démarre le serveur sans fenêtre de console et attend qu'il écoute. */
export function startServer(location: ServerLocation, parentPid: number, timeoutMs = START_TIMEOUT_MS): Promise<RunningServer> {
  const child = spawn(location.python, serverArgs(parentPid), {
    cwd: location.codeDir,
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  return new Promise((resolve, reject) => {
    let output = '';
    let pending = '';
    const fail = (message: string): void => {
      clearTimeout(timer);
      child.kill();
      reject(new ServerError(`${message}${output ? `\n\n${output.slice(-2000)}` : ''}`));
    };
    const timer = setTimeout(() => fail(`Le serveur ne répond pas après ${timeoutMs / 1000} s.`), timeoutMs);
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stderr.on('data', (chunk: string) => (output += chunk));
    child.stdout.on('data', (chunk: string) => {
      output += chunk;
      pending += chunk;
      const lines = pending.split('\n');
      pending = lines.pop() ?? '';
      for (const line of lines) {
        const ready = parseReadyLine(line);
        if (ready) {
          clearTimeout(timer);
          resolve({ process: child, ready });
          return;
        }
      }
    });
    child.once('error', (error) => fail(`Le serveur n'a pas pu être lancé (${location.python}) : ${error.message}`));
    child.once('exit', (code) => fail(`Le serveur s'est arrêté au démarrage (code ${code ?? 'inconnu'}).`));
  });
}

/** Arrête le serveur (il n'a rien à enregistrer : arrêt immédiat). */
export function stopServer(server: RunningServer | null): void {
  if (server && server.process.exitCode === null && !server.process.killed) server.process.kill();
}

/**
 * Arrête le serveur et attend qu'il soit sorti (au plus `timeoutMs`) : avant une mise à jour, le Python
 * embarqué doit être libéré pour que l'installateur puisse le remplacer.
 */
export function stopServerAndWait(server: RunningServer | null, timeoutMs = 5000): Promise<void> {
  if (!server || server.process.exitCode !== null || server.process.signalCode !== null) return Promise.resolve();
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, timeoutMs);
    server.process.once('exit', () => {
      clearTimeout(timer);
      resolve();
    });
    server.process.kill();
  });
}

/** Vrai si la vue « Analyses » du serveur (GET /api/analyses) montre une analyse ou un déplacement des données en cours. */
export function analysisRunning(view: unknown): boolean {
  if (typeof view !== 'object' || view === null) return false;
  const { running, moving } = view as { running?: unknown; moving?: unknown };
  return running != null || moving === true;
}
