// Écrit electron/icon.png, l'icône de l'appli installée (`npm run icon`), avec le dessin de electron/icon.ts.
import { writeFile } from 'node:fs/promises';
import { iconPng } from '../dist-electron/icon.js';

await writeFile(new URL('../electron/icon.png', import.meta.url), iconPng(512, { tile: true }));
