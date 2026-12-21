// Génère les types TypeScript des formats de données depuis docs/schemas/*.schema.json.
//
//   npm run gen:types            réécrit src/formats/generated/
//   npm run gen:types -- --check échoue si les fichiers générés ne sont plus à jour (CI)
//
// Les schémas sont la seule source : on ne retouche jamais un fichier généré à la main.
import { readdir, readFile, writeFile, mkdir, rm } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { compile } from 'json-schema-to-typescript';

const here = path.dirname(fileURLToPath(import.meta.url));
const schemaDir = path.resolve(here, '../../docs/schemas');
const outDir = path.resolve(here, '../src/formats/generated');
const check = process.argv.includes('--check');

const banner = (file) =>
  `/* Fichier généré par \`npm run gen:types\` depuis docs/schemas/${file}. Ne pas modifier à la main. */`;

// « race-view » → « RaceView » : le nom du fichier de schéma donne celui du type.
const pascal = (name) => name.split('-').map((part) => part.charAt(0).toUpperCase() + part.slice(1)).join('');

const files = (await readdir(schemaDir)).filter((f) => f.endsWith('.schema.json')).sort();
if (files.length === 0) throw new Error(`Aucun schéma dans ${schemaDir}`);

const outputs = new Map();
const roots = [];
for (const file of files) {
  const name = file.replace('.schema.json', '');
  const schema = JSON.parse(await readFile(path.join(schemaDir, file), 'utf8'));
  // Nom du type racine : « CourseDoc », « AnalyseDoc »… (le titre du schéma est une phrase en français).
  const rootType = `${pascal(name)}Doc`;
  // « $id » est retiré, sinon il sert de nom de type.
  const { title, ...rest } = schema;
  delete rest.$id;
  const description = [title, rest.description].filter(Boolean).join('\n\n');
  const ts = await compile({ ...rest, title: rootType, description }, rootType, {
    bannerComment: banner(file),
    additionalProperties: true, // les schémas acceptent les champs en plus (mineure plus récente)
    strictIndexSignatures: true,
    unknownAny: true,
    style: { singleQuote: true, printWidth: 110 },
    cwd: schemaDir,
  });
  outputs.set(`${name}.schema.ts`, ts);
  roots.push({ name, rootType });
}

outputs.set(
  'index.ts',
  [
    '/* Fichier généré par `npm run gen:types`. Ne pas modifier à la main. */',
    ...roots.map(({ name, rootType }) => `export type { ${rootType} } from './${name}.schema';`),
    '',
  ].join('\n'),
);

if (check) {
  const stale = [];
  for (const [file, content] of outputs) {
    const current = await readFile(path.join(outDir, file), 'utf8').catch(() => null);
    if (current !== content) stale.push(file);
  }
  const extra = (await readdir(outDir).catch(() => [])).filter((f) => !outputs.has(f));
  if (stale.length || extra.length) {
    console.error(
      `Types des formats périmés (${[...stale, ...extra].join(', ')}). Lancer \`npm run gen:types\` dans app/ et committer.`,
    );
    process.exit(1);
  }
  console.log(`Types des formats à jour (${outputs.size} fichiers).`);
} else {
  await rm(outDir, { recursive: true, force: true });
  await mkdir(outDir, { recursive: true });
  for (const [file, content] of outputs) await writeFile(path.join(outDir, file), content);
  console.log(`${outputs.size} fichiers écrits dans ${path.relative(process.cwd(), outDir)}`);
}
