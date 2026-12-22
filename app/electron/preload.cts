// Pont entre la fenêtre et l'interface : les mises à jour (electron/updates.ts) et le choix d'un dossier (page Réglages).
// Fichier CommonJS (.cts) : une fenêtre isolée (sandbox) ne charge pas de preload en module ES.
// eslint-disable-next-line @typescript-eslint/no-require-imports -- forme imposée en CommonJS avec verbatimModuleSyntax
import electron = require('electron');

const { contextBridge, ipcRenderer } = electron;

contextBridge.exposeInMainWorld('iretro', {
  /** Fenêtre de Windows pour choisir un dossier ou un programme ; null si on l'annule. */
  choosePath: (kind: 'folder' | 'file', current: string | null): Promise<unknown> => ipcRenderer.invoke('paths:choose', kind, current),
  updates: {
    /** La version installée et où en est la suivante (UpdateState). */
    state: (): Promise<unknown> => ipcRenderer.invoke('updates:state'),
    /** Installe la version prête et relance l'appli ; refusé pendant une analyse (InstallRefusal). */
    install: (): Promise<unknown> => ipcRenderer.invoke('updates:install'),
    /** Appelé à chaque changement ; renvoie de quoi se désabonner. */
    onChange: (listener: (state: unknown) => void): (() => void) => {
      const forward = (_event: unknown, state: unknown): void => listener(state);
      ipcRenderer.on('updates:changed', forward);
      return () => ipcRenderer.removeListener('updates:changed', forward);
    },
  },
});
