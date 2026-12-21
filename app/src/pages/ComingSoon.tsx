import { EmptyState, PageHeader } from '@/components';

/** Page pas encore construite : son contenu se décide d'abord avec Quentin (voir CLAUDE.md, section appli). */
export function ComingSoon({ title }: { title: string }) {
  return (
    <>
      <PageHeader title={title} />
      <EmptyState title="Cette page n’est pas encore construite." />
    </>
  );
}
