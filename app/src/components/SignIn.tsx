// Page web privée : le seul écran sans connexion. Le mot de passe se tape une fois par appareil.
import { useState } from 'react';
import styles from './SignIn.module.css';

export interface SignInProps {
  name: string;
  /** Essaie ce mot de passe ; `null` s'il est bon, sinon pourquoi il est refusé. */
  onSubmit: (password: string) => Promise<string | null>;
  /** Faux dans le catalogue, où il n'est pas seul à l'écran. */
  focus?: boolean;
}

export function SignIn({ name, onSubmit, focus = true }: SignInProps) {
  const [password, setPassword] = useState('');
  const [refused, setRefused] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <form
      className={styles.root}
      onSubmit={(event) => {
        event.preventDefault();
        setBusy(true);
        void onSubmit(password).then((reason) => {
          setBusy(false);
          setRefused(reason);
        });
      }}
    >
      <p className={styles.name}>{name}</p>
      {/* Un nom fixe, caché : le navigateur propose alors de retenir le mot de passe. */}
      <input className={styles.user} type="text" name="username" autoComplete="username" value={name} readOnly tabIndex={-1} aria-hidden="true" />
      <input
        className={styles.password}
        type="password"
        name="password"
        autoComplete="current-password"
        placeholder="Mot de passe"
        aria-label="Mot de passe"
        aria-invalid={refused !== null}
        autoFocus={focus}
        value={password}
        onChange={(event) => setPassword(event.target.value)}
      />
      <button className={styles.enter} type="submit" disabled={busy || password === ''}>
        Entrer
      </button>
      <p className={styles.refused} role="alert">
        {refused}
      </p>
    </form>
  );
}
