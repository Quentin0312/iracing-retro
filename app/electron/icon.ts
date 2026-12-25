// L'icône de l'appli : un tour de piste (l'anneau) autour d'un bouton lecture. Dessinée ici pour chaque taille
// demandée par Windows, donc nette partout ; près de l'horloge, l'anneau se remplit avec l'analyse en cours.
// Aucune dépendance à Electron : `scripts/make-icon.mjs` s'en sert pour l'icône de l'installateur.
import { crc32, deflateSync } from 'node:zlib';

type Color = readonly [number, number, number];
// Mêmes valeurs que src/design/tokens.css.
const LIGHT: Color = [0xe8, 0xec, 0xf1]; // --color-text
const DARK: Color = [0x0e, 0x11, 0x16]; // --color-bg
const ORANGE: Color = [0xff, 0x7a, 0x45]; // --color-accent

export interface IconOptions {
  /** Avancement de l'analyse, de 0 à 1 ; absent quand rien ne tourne. */
  progress?: number;
  /** La barre des tâches est claire : le dessin passe en sombre. */
  lightTaskbar?: boolean;
  /** Icône de l'appli (bureau, menu Démarrer) : sur un carré sombre arrondi, bouton orange. */
  tile?: boolean;
}

const SAMPLES = 4; // par pixel et par côté, pour des bords lisses

/** Couleur et opacité au point (x, y), de −1 à 1 depuis le centre. */
function paint(x: number, y: number, { progress, lightTaskbar = false, tile = false }: IconOptions): readonly [Color, number] | null {
  const scale = tile ? 0.68 : 0.98;
  const [u, v] = [x / scale, y / scale];
  const radius = Math.hypot(u, v);
  const ink = lightTaskbar && !tile ? DARK : LIGHT;
  if (radius <= 1 && radius >= 0.77) {
    if (progress === undefined) return [ink, 1];
    const turn = (Math.atan2(u, -v) / (2 * Math.PI) + 1) % 1; // départ en haut, sens horaire
    return turn <= progress ? [ORANGE, 1] : [ink, 0.3];
  }
  // Triangle de lecture, un peu à droite du centre pour paraître centré.
  if (u >= -0.26 && u <= 0.5 && Math.abs(v) <= ((0.5 - u) / 0.76) * 0.46) return [tile ? ORANGE : ink, 1];
  if (!tile) return null;
  const corner = 0.44;
  const [dx, dy] = [Math.max(0, Math.abs(x) - (1 - corner)), Math.max(0, Math.abs(y) - (1 - corner))];
  return Math.hypot(dx, dy) <= corner ? [DARK, 1] : null;
}

/** Les pixels RVBA de l'icône, ligne par ligne. */
export function iconPixels(size: number, options: IconOptions = {}): Buffer {
  const pixels = Buffer.alloc(size * size * 4);
  for (let row = 0; row < size; row++) {
    for (let column = 0; column < size; column++) {
      let [r, g, b, a] = [0, 0, 0, 0];
      for (let i = 0; i < SAMPLES * SAMPLES; i++) {
        const x = ((column + ((i % SAMPLES) + 0.5) / SAMPLES) / size) * 2 - 1;
        const y = ((row + (Math.floor(i / SAMPLES) + 0.5) / SAMPLES) / size) * 2 - 1;
        const hit = paint(x, y, options);
        if (!hit) continue;
        const [color, alpha] = hit;
        [r, g, b, a] = [r + color[0] * alpha, g + color[1] * alpha, b + color[2] * alpha, a + alpha];
      }
      if (a === 0) continue;
      const at = (row * size + column) * 4;
      pixels.set([Math.round(r / a), Math.round(g / a), Math.round(b / a), Math.round((a / SAMPLES ** 2) * 255)], at);
    }
  }
  return pixels;
}

function chunk(type: string, data: Buffer): Buffer {
  const body = Buffer.concat([Buffer.from(type, 'latin1'), data]);
  const out = Buffer.alloc(body.length + 8);
  out.writeUInt32BE(data.length, 0);
  body.copy(out, 4);
  out.writeUInt32BE(crc32(body), body.length + 4);
  return out;
}

/** L'icône en PNG, `size` pixels de côté. */
export function iconPng(size: number, options: IconOptions = {}): Buffer {
  const pixels = iconPixels(size, options);
  const lines = Buffer.alloc(size * (size * 4 + 1)); // chaque ligne commence par son filtre (0 : aucun)
  for (let row = 0; row < size; row++) pixels.copy(lines, row * (size * 4 + 1) + 1, row * size * 4, (row + 1) * size * 4);
  const header = Buffer.alloc(13);
  header.writeUInt32BE(size, 0);
  header.writeUInt32BE(size, 4);
  header.set([8, 6, 0, 0, 0], 8); // 8 bits par couleur, RVBA
  return Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), chunk('IHDR', header), chunk('IDAT', deflateSync(lines)), chunk('IEND', Buffer.alloc(0))]);
}
