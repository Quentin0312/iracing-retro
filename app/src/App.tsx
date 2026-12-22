import { AppShell, AppVersion, type NavItem } from '@/components';
import { useAppUpdates } from '@/lib/updates';
import { useHashRoute } from '@/lib/useHashRoute';
import { Catalogue } from '@/catalogue/Catalogue';
import { AnalysesPage } from '@/pages/AnalysesPage';
import { MomentsPage } from '@/pages/MomentsPage';
import { RacePage } from '@/pages/RacePage';
import { RacesPage } from '@/pages/RacesPage';
import { SettingsPage } from '@/pages/SettingsPage';
import { WeekPage } from '@/pages/WeekPage';

// Les pages de l'appli, dans l'ordre du menu (maquette validée). « catalogue » n'est pas dans le menu :
// c'est la page des développeurs, à l'adresse #/catalogue, qui sert aussi aux tests visuels.
// « course/<id> » : la page Une course (sans id : la dernière ouverte, sinon la plus récente).
const ROUTES = ['courses', 'course', 'semaine', 'moments', 'analyses', 'reglages', 'catalogue'] as const;
type Route = (typeof ROUTES)[number];
type Page = Exclude<Route, 'catalogue'>;

// Accueil et Progression, dans la maquette, reviennent dans le menu quand leur page existe : l'Accueil se
// décidera à l'usage, Progression attend l'accès officiel d'iRacing. D'ici là, l'appli s'ouvre sur Mes courses.
// Mes courses sert à choisir une course ; Une course montre la dernière ouverte (spec, 20/12).
const NAV: readonly NavItem<Page>[] = [
  { id: 'courses', label: 'Mes courses' },
  { id: 'course', label: 'Une course' },
  { id: 'semaine', label: 'La semaine' },
  { id: 'moments', label: 'Mes moments' },
  { id: 'analyses', label: 'Analyses' },
  { id: 'reglages', label: 'Réglages', end: true },
];

// « moments/toutes » : la grille de Mes moments ; sans paramètre, une action à la fois.
const MOMENTS_GRID = 'toutes';

const LAST_RACE_KEY = 'iretro.derniere-course';

// La course ouverte est retenue, même d'un lancement de l'appli à l'autre, une fois chargée : une
// adresse fausse ou une course disparue ne prend pas la place de la dernière vraie course.
function rememberRace(id: string): void {
  try {
    window.localStorage.setItem(LAST_RACE_KEY, id);
  } catch {
    // Stockage indisponible : le menu ouvrira la course la plus récente.
  }
}

function lastRace(): string | null {
  try {
    return window.localStorage.getItem(LAST_RACE_KEY);
  } catch {
    return null;
  }
}

export function App() {
  const [route, navigate, param] = useHashRoute<Route>(ROUTES, 'courses');
  const updates = useAppUpdates();
  if (route === 'catalogue') return <Catalogue />;
  const page = NAV.find((item) => item.id === route) ?? NAV[0];
  if (!page) return null;
  const openRace = (id: string) => navigate('course', id);
  const onNavigate = (id: Page) => {
    const last = id === 'course' ? lastRace() : null;
    navigate(id, last ?? undefined);
  };
  return (
    <AppShell
      name="Rétro iRacing"
      items={NAV}
      current={page.id}
      onNavigate={onNavigate}
      aside={
        updates && (
          <AppVersion
            version={updates.version}
            next={updates.next}
            downloading={updates.downloading}
            failed={updates.failed}
            blocked={updates.blocked}
            onUpdate={updates.install}
          />
        )
      }
    >
      {route === 'course' ? (
        <RacePage raceId={param} onOpenRace={openRace} onBack={() => navigate('courses')} onShown={rememberRace} />
      ) : route === 'moments' ? (
        <MomentsPage grid={param === MOMENTS_GRID} onGrid={(grid) => navigate('moments', grid ? MOMENTS_GRID : undefined)} />
      ) : route === 'analyses' ? (
        <AnalysesPage />
      ) : route === 'reglages' ? (
        <SettingsPage />
      ) : route === 'semaine' ? (
        <WeekPage weekKey={param} onOpenWeek={(key) => navigate('semaine', key)} />
      ) : (
        <RacesPage onOpenRace={openRace} />
      )}
    </AppShell>
  );
}
