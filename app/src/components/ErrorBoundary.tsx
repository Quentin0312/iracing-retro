import { Component, type ReactNode } from 'react';
import { Button } from './Controls';
import { EmptyState } from './EmptyState';

export interface ErrorBoundaryProps {
  /** Ce qui est montré (l'adresse de la page) : quand il change, on repart d'une page saine. */
  shown: string;
  children: ReactNode;
}

/**
 * Une page qui plante sur des données imprévues laisse sa place à un message : sans lui, React retire
 * toute l'interface et la fenêtre reste vide, menu compris. L'erreur elle-même reste dans la console.
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  override componentDidUpdate(previous: ErrorBoundaryProps): void {
    if (this.state.failed && previous.shown !== this.props.shown) this.setState({ failed: false });
  }

  override render(): ReactNode {
    if (!this.state.failed) return this.props.children;
    return (
      <EmptyState title="Cette page ne s’affiche pas.">
        <Button onClick={() => this.setState({ failed: false })}>Réessayer</Button>
      </EmptyState>
    );
  }
}
