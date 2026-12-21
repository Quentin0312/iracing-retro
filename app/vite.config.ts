import path from 'node:path';
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

const here = path.dirname(fileURLToPath(import.meta.url));
// Serveur local des données (python -m iretro.server) : Vite lui relaie les données et les vidéos.
const api = `http://127.0.0.1:${process.env['IRETRO_PORT'] ?? '8765'}`;

export default defineConfig({
  // Chemins relatifs : la même build se charge depuis Electron (file://) et depuis un serveur local.
  base: './',
  plugins: [react()],
  resolve: { alias: { '@': path.resolve(here, 'src') } },
  server: { port: 5173, strictPort: true, proxy: { '/api': api, '/media': api } },
  preview: { proxy: { '/api': api, '/media': api } },
  test: {
    include: ['src/**/*.test.ts', 'src/**/*.test.tsx', 'electron/**/*.test.ts'],
    environment: 'node',
    env: { TZ: 'Europe/Paris' },
  },
});
