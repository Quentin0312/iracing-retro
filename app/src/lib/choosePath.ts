// Choisir un dossier ou un programme : par la fenêtre de Windows dans l'appli (pont window.iretro,
// electron/preload.cts). Dans un navigateur, ce pont n'existe pas : la page fait écrire le chemin.
type ChoosePath = (kind: 'folder' | 'file', current: string | null) => Promise<unknown>;

/** La fenêtre de Windows, ou `null` hors de l'appli. Elle rend le chemin choisi, `null` si on l'annule. */
export function nativeChooser(): ((kind: 'folder' | 'file', current: string | null) => Promise<string | null>) | null {
  const choose = (window as { iretro?: { choosePath?: ChoosePath } }).iretro?.choosePath;
  if (!choose) return null;
  return async (kind, current) => {
    const path = await choose(kind, current);
    return typeof path === 'string' ? path : null;
  };
}
