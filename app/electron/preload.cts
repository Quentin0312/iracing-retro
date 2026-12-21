// Pont entre la fenêtre et l'interface : seulement les mises à jour (electron/updates.ts).
// Fichier CommonJS (.cts) : une fenêtre isolée (sandbox) ne charge pas de preload en module ES.
// eslint-disable-next-line @typescript-eslint/no-require-imports -- forme imposée en CommonJS avec verbatimModuleSyntax
import electron = require('electron');

const { contextBridge, ipcRenderer } = electron;

contextBridge.exposeInMainWorld('iretro', {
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
