// Au lancement : manque-t-il sur le PC quelque chose de nouveau pour analyser (GET /api/pc-check) ? La page Réglages
// s'ouvre alors, une seule fois par manque : ce qui a déjà été montré ne revient pas à chaque lancement.
import fs from 'node:fs/promises';

const TIMEOUT_MS = 20_000; // la première question à Windows (son, écrans) peut être lente

interface PcItem {
  id: string;
  ok: boolean | null;
}

/** Ce qui manque et doit rester noté, et s'il y a du nouveau. Un état inconnu (null) garde ce qui était noté. */
export function compareMissing(items: readonly PcItem[], shown: readonly string[]): { missing: string[]; isNew: boolean } {
  const missing = items.filter((item) => item.ok === false || (item.ok === null && shown.includes(item.id))).map((item) => item.id);
  return { missing, isNew: missing.some((id) => !shown.includes(id)) };
}

async function readShown(file: string): Promise<string[]> {
  try {
    const doc = JSON.parse(await fs.readFile(file, 'utf8')) as { missing?: unknown };
    return Array.isArray(doc.missing) ? doc.missing.map(String) : [];
  } catch {
    return []; // premier lancement
  }
}

/** S'il manque quelque chose qui n'a pas encore été montré, `show` l'affiche et dit si c'est fait ; `file` retient ce qui a été vu. */
export async function showNewlyMissing(serverUrl: string, file: string, show: () => boolean): Promise<void> {
  try {
    const response = await fetch(new URL('api/pc-check', serverUrl), { signal: AbortSignal.timeout(TIMEOUT_MS) });
    if (!response.ok) return;
    const { items } = (await response.json()) as { items: PcItem[] };
    const { missing, isNew } = compareMissing(items, await readShown(file));
    if (isNew && !show()) return; // pas vu : à montrer au prochain lancement
    await fs.writeFile(file, JSON.stringify({ missing }));
  } catch {
    // Le serveur n'a pas répondu, ou la note ne s'écrit pas : au prochain lancement.
  }
}
