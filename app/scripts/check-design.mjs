// Garde-fou des règles de design : les couleurs et les tailles de texte ne s'écrivent que dans
// src/design/tokens.css. Partout ailleurs on utilise var(--…). Lancé par `npm run lint` et en CI.
import { readdir, readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const src = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../src');
const SKIP = [path.join('design', 'tokens.css'), path.join('formats', 'generated')];

const RULES = [
  { test: /#[0-9a-fA-F]{3,8}\b(?![\w-])/, only: /\.(css|tsx)$/, message: 'couleur en dur : utiliser un jeton var(--color-…)' },
  { test: /\b(rgb|rgba|hsl|hsla|oklch)\(/, only: /\.(css|tsx)$/, message: 'couleur en dur : utiliser un jeton var(--color-…)' },
  { test: /font-size:(?!\s*var\()[^;]+;/, only: /\.css$/, message: 'taille de texte en dur : utiliser var(--font-size-…)' },
  { test: /fontSize\s*[:=]/, only: /\.tsx$/, message: 'taille de texte dans le code : passer par un composant ou une classe CSS' },
  { test: /font-family:(?!\s*var\()[^;]+;/, only: /\.css$/, message: 'police en dur : utiliser var(--font-sans) ou var(--font-mono)' },
  { test: /\b(color|background|fill|stroke)\s*:\s*['"](?!var\(|none|transparent|currentColor)/, only: /\.tsx$/, message: 'couleur dans le code : passer par un jeton' },
  { test: /name="info"/, only: /(?<!InfoTip)\.tsx$/, message: "icône d'aide sans aide au survol : utiliser InfoTip, ou retirer l'icône" },
];

async function* walk(dir) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) yield* walk(full);
    else yield full;
  }
}

const problems = [];
for await (const file of walk(src)) {
  const relative = path.relative(src, file);
  if (SKIP.some((skip) => relative.startsWith(skip))) continue;
  const lines = (await readFile(file, 'utf8')).split('\n');
  lines.forEach((line, index) => {
    if (/^\s*(\/\/|\/?\*)/.test(line)) return; // commentaire
    for (const rule of RULES) {
      if (rule.only.test(file) && rule.test.test(line)) problems.push(`src/${relative}:${index + 1} ${rule.message}\n    ${line.trim()}`);
    }
  });
}

if (problems.length) {
  console.error(`Règles de design : ${problems.length} écart(s).\n\n${problems.join('\n')}`);
  process.exit(1);
}
console.log('Règles de design : aucune couleur ni taille de texte en dur hors de src/design/tokens.css.');
