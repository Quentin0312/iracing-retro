# Appli graphique

Electron + React + Vite + TypeScript strict. Les règles à suivre pour y travailler sont dans
`CLAUDE.md` à la racine, section « Appli graphique ».

```
npm ci
npm run dev            # interface dans le navigateur (http://localhost:5173, catalogue : #/catalogue)
npm run electron       # build puis fenêtre Electron (lance le serveur : IRETRO_PYTHON, .venv ou python du PATH)
npm run check          # types des formats, TypeScript, lint, règles de design, tests unitaires
npm run test:visual    # contrôles de mise en page en 1280×1024 et 1920×1080 (captures comparées en CI seulement)
npm run gen:types      # types TypeScript depuis docs/schemas/
npm run runtime        # (Windows) Python embarqué, code et ffmpeg dans build/runtime/
npm run dist           # (Windows) installateur dans release/ (docs/installation.md)
```

| Dossier | Contenu |
| --- | --- |
| `electron/` | fenêtre Electron, sans logique métier : démarre et arrête le serveur Python (`server.ts`) |
| `src/design/` | design tokens (`tokens.css`) et styles de base |
| `src/components/` | composants réutilisables, exportés par `index.ts` |
| `src/lib/` | mise en forme des valeurs, périodes, échelles des graphiques |
| `src/formats/generated/` | types des fichiers de données, générés |
| `src/catalogue/` | catalogue des composants avec des données inventées |
| `src/pages/` | les pages de l'appli (à venir) |
| `tests/visual/` | tests Playwright et captures de référence |
