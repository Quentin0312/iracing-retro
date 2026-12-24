// Page « Réglages » : les libellés et les choix proposés. Les valeurs et leurs limites sont jugées par le
// serveur (iretro.settings_view) ; ici, seulement ce qui se lit. Logique pure, testée (settings.test.ts).
import type { PcViewDoc, SettingsViewDoc } from '@/formats/generated';
import { formatDisk } from './analyses';
import { formatNumber } from './format';

export type SettingsView = SettingsViewDoc;
export type SettingValues = SettingsView['values'];
export type PathSetting = SettingsView['paths'][number];

const NBSP = '\u00a0';

/** Les dossiers et programmes, dans l'ordre de la page. */
export const PATH_LABELS: Record<PathSetting['id'], string> = {
  iracing: 'Documents d’iRacing',
  replays: 'Replays d’iRacing',
  videos: 'Vidéos d’iRacing',
  telemetry: 'Télémétrie d’iRacing',
  app_settings: 'Réglages de l’appli iRacing',
  app: 'Appli iRacing (lancement)',
  simulator: 'Simulateur iRacing (installation)',
  ffmpeg: 'ffmpeg (montage des vidéos)',
};
export const PATH_ORDER = Object.keys(PATH_LABELS) as PathSetting['id'][];

export type NumberSetting = 'frame_rate' | 'max_tries' | 'max_race_hours' | 'max_wait_hours' | 'min_free_gb' | 'video_lead_s';

const hours = (value: number): string => {
  const whole = Math.floor(value);
  const minutes = Math.round((value - whole) * 60);
  if (minutes === 0) return `${whole}${NBSP}h`;
  return whole === 0 ? `${minutes}${NBSP}min` : `${whole}${NBSP}h${NBSP}${String(minutes).padStart(2, '0')}`;
};

const NUMBERS: Record<NumberSetting, { choices: readonly number[]; label: (value: number) => string }> = {
  frame_rate: { choices: [60, 30], label: (v) => formatNumber(v) },
  max_tries: { choices: [1, 2, 3, 4, 5], label: (v) => formatNumber(v) },
  max_race_hours: { choices: [1, 2, 3, 4, 6, 8, 12], label: hours },
  max_wait_hours: { choices: [0, 0.5, 1, 2, 3, 4, 6], label: (v) => (v === 0 ? 'ne pas attendre' : hours(v)) },
  min_free_gb: { choices: [10, 20, 30, 50, 100, 200], label: formatDisk },
  video_lead_s: { choices: [0, 2, 3, 5, 8, 10, 15], label: (v) => `${formatNumber(v, Number.isInteger(v) ? 0 : 1)}${NBSP}s` },
};

/** Les choix d'un réglage chiffré ; une valeur écrite à la main dans le fichier de réglages y figure aussi. */
export function numberOptions(id: NumberSetting, value: number): { id: string; label: string }[] {
  const { choices, label } = NUMBERS[id];
  const all = choices.includes(value) ? choices : [...choices, value].sort((a, b) => a - b);
  return all.map((choice) => ({ id: String(choice), label: label(choice) }));
}

export const SOUND_OPTIONS: readonly { id: SettingValues['sound']; label: string }[] = [
  { id: 'virtual', label: 'seulement dans la vidéo' },
  { id: 'speakers', label: 'aussi dans les enceintes' },
];

/** Ce que dit la fenêtre avant de déplacer les données : une phrase. */
export function moveSentence(check: { target: string; size_gb: number; same_disk: boolean }): string {
  const size = check.size_gb < 1 ? `Moins d’1${NBSP}Go` : formatDisk(check.size_gb);
  return check.same_disk ? `Vers ${check.target}, sur le même disque : c’est immédiat.` : `${size} à copier vers ${check.target} : laisse l’appli ouverte jusqu’à la fin.`;
}

type Move = NonNullable<SettingsView['move']>;

/** Où en est le déplacement. L'avancement du serveur couvre la copie puis sa vérification, moitié-moitié. */
export function moveDetail({ phase, progress }: Pick<Move, 'phase' | 'progress'>): string {
  if (phase === 'finish') return 'Fin du déplacement · laisser l’appli ouverte';
  const [step, share] = phase === 'copy' ? ['Copie', progress * 2] : ['Vérification de la copie', progress * 2 - 1];
  return `${step} · ${Math.round(Math.min(1, Math.max(0, share)) * 100)}${NBSP}% · laisser l’appli ouverte`;
}

export type PcItem = PcViewDoc['items'][number];

/** Ce qui peut manquer sur le PC : le mot de la page, à quoi ça sert (au survol) et où le trouver. */
export const PC_ITEMS: Record<PcItem['id'], { label: string; use: string; url?: string }> = {
  iracing: { label: 'iRacing', use: 'Appli ou simulateur introuvable : emplacements plus bas' },
  telemetry: { label: 'Télémétrie', use: 'iRacing n’enregistre pas mes pédales ni mon volant' },
  screen: { label: 'Écran virtuel', use: 'Virtual Display Driver : iRacing s’y ouvre pendant le filmage', url: 'https://github.com/VirtualDrivers/Virtual-Display-Driver/releases' },
  sound: { label: 'Câble audio', use: 'VB-CABLE : le son de la vidéo sans passer par les enceintes', url: 'https://vb-audio.com/Cable/' },
  sound_free: { label: 'Câble audio par défaut', use: 'Windows envoie tout son dans VB-CABLE : choisir les enceintes comme sortie par défaut' },
  graphics: { label: 'Pilote NVIDIA', use: 'La carte graphique compresse les vidéos', url: 'https://www.nvidia.com/fr-fr/drivers/' },
};
