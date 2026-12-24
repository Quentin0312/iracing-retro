import js from '@eslint/js';
import reactHooks from 'eslint-plugin-react-hooks';
import globals from 'globals';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  { ignores: ['dist', 'dist-electron', 'src/formats/generated', 'test-results', 'playwright-report'] },
  js.configs.recommended,
  ...tseslint.configs.strictTypeChecked,
  {
    languageOptions: {
      parserOptions: { projectService: { allowDefaultProject: ['eslint.config.js', 'scripts/*.mjs'] }, tsconfigRootDir: import.meta.dirname },
    },
  },
  {
    files: ['src/**/*.{ts,tsx}'],
    languageOptions: { globals: globals.browser },
    plugins: { 'react-hooks': reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      '@typescript-eslint/no-confusing-void-expression': ['error', { ignoreArrowShorthand: true }],
      '@typescript-eslint/restrict-template-expressions': ['error', { allowNumber: true }],
      // Une page assemble les composants : elle ne va pas chercher un fichier interne d'un autre dossier.
      'no-restricted-imports': ['error', { patterns: [{ group: ['../*/*', '../../*'], message: 'Importer par @/… (alias de src/).' }] }],
    },
  },
  {
    files: ['src/pages/**/*.{ts,tsx}', 'src/catalogue/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-syntax': [
        'error',
        {
          selector: "JSXAttribute[name.name=/^(style|className)$/]",
          message: 'Une page ne porte ni style ni classe : utiliser ou étendre un composant de src/components.',
        },
      ],
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            { group: ['../*/*', '../../*', '../components', '../lib/*'], message: 'Importer par @/… (alias de src/).' },
            { group: ['@/components/*'], message: 'Importer depuis @/components (l’index), pas un fichier interne.' },
            { group: ['*.module.css', 'd3-*'], message: 'Une page n’a ni CSS ni tracé à elle : ajouter ou étendre un composant dans src/components.' },
          ],
        },
      ],
    },
  },
  {
    files: ['scripts/**', 'eslint.config.js', '*.config.ts', 'electron/**', 'tests/**'],
    languageOptions: { globals: globals.node },
    extends: [tseslint.configs.disableTypeChecked],
  },
  {
    files: ['tests/visual/**/*.spec.ts'],
    rules: {
      // Trop tôt : avant que la page soit dessinée, aucune police n'est demandée, et l'attente est déjà finie.
      'no-restricted-syntax': ['error', { selector: "MemberExpression[object.property.name='fonts'][property.name='ready']", message: 'Attendre les polices par loadFonts (tests/visual/layout.ts).' }],
    },
  },
);
