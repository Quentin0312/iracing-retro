// Page « Analyses », validée par Quentin le 20/12 sur la maquette (spec de l'appli, section Analyses) :
// l'espace libre sur le disque en haut ; « À analyser » (l'analyse en cours, les courses en attente avec
// l'heure où chacune sera prête, « Tout analyser maintenant » et « Éteindre le PC à la fin ») ;
// « Analyse automatique » (réglage appliqué sans bouton Enregistrer) ; « Historique », une ligne par nuit.
// L'analyse en cours dit son étape réelle (« Filmage dans iRacing ») et s'arrête par « Arrêter l'analyse », demandés par Quentin le 20/12.
// « Supprimer toutes les analyses » (demandé le 21/12, pour tout refaire) se confirme en répondant à une question, comme sur GitHub.
import { useMemo, useState } from 'react';
import { Button, Card, Checkbox, ConfirmDialog, DataTable, EmptyState, Grid, Icon, Inline, PageHeader, ProgressBar, Select, Stack, Stat, StatRow } from '@/components';
import { postAction, useAnalyses } from '@/lib/api';
import {
  formatCapacity,
  formatClock,
  formatDisk,
  formatLaunchTime,
  formatNextRun,
  formatNight,
  formatReadyIn,
  formatStep,
  isResetAnswer,
  nightLines,
  raceLabel,
  RESET_QUESTION,
  resetText,
  type AnalysesView,
} from '@/lib/analyses';

type Queued = AnalysesView['queue'][number];
type Night = AnalysesView['history'][number];

const LAUNCH_TIMES = ['22:00', '23:00', '00:00', '01:00', '02:00', '03:00', '04:00'];

export function AnalysesPage() {
  const { resource, reload } = useAnalyses();
  // Ce qu'on s'apprête à lancer : une course (son id) ou tout ce qui attend (null) ; la fenêtre demande alors s'il faut éteindre le PC.
  const [asking, setAsking] = useState<{ id: string | null } | null>(null);
  const [askingStop, setAskingStop] = useState(false);
  const [askingReset, setAskingReset] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // L'heure de l'ouverture de la page : « aujourd'hui », « hier » partent d'elle.
  const [now] = useState(() => new Date());

  const view = resource.status === 'ready' ? resource.data : null;
  const launchOptions = useMemo(() => {
    const times = view && !LAUNCH_TIMES.includes(view.auto.time) ? [...LAUNCH_TIMES, view.auto.time].sort() : LAUNCH_TIMES;
    return times.map((time) => ({ id: time, label: formatLaunchTime(time) }));
  }, [view]);

  if (resource.status === 'error') {
    return (
      <>
        <PageHeader title="Analyses" />
        {resource.kind === 'offline' ? (
          <EmptyState title="L’appli ne trouve pas ses données.">Le serveur des données ne répond pas : le lancer avec python -m iretro.server.</EmptyState>
        ) : (
          <EmptyState title="L’état des analyses ne se lit pas." />
        )}
      </>
    );
  }
  if (!view) {
    return (
      <>
        <PageHeader title="Analyses" />
        <EmptyState title="Chargement des analyses…" />
      </>
    );
  }

  const act = async (path: '/api/analyses/run' | '/api/analyses/stop' | '/api/analyses/settings' | '/api/analyses/reset', body: Record<string, unknown>) => {
    setBusy(true);
    setProblem(null);
    const result = await postAction(path, body);
    if (!result.ok) setProblem(result.message);
    setBusy(false);
    reload();
  };
  const setAuto = (change: Partial<{ nightly: boolean; time: string; shutdown: boolean }>) =>
    void act('/api/analyses/settings', { nightly: view.auto.nightly, time: view.auto.time, shutdown: view.auto.shutdown, ...change });

  const { running, queue, auto } = view;
  const waiting = queue.length + (running ? 1 : 0);
  const canLaunch = view.can_run && !running && !busy;

  return (
    <Stack>
      <PageHeader
        title="Analyses"
        filters={
          <StatRow>
            <Stat label="Espace libre sur le disque" value={formatDisk(view.disk.free_gb)} detail={`place pour ${formatCapacity(view.disk.races_left)}`} />
          </StatRow>
        }
      />
      {problem && <EmptyState title="L’action n’a pas été faite.">{problem}</EmptyState>}
      <Grid columns={3}>
        <Card
          title={`À analyser (${queue.length})`}
          span={2}
          action={
            <Inline>
              {running && view.can_run ? (
                // Pendant une analyse, l'action du bloc est de l'arrêter (rien d'autre ne peut partir).
                <Button disabled={busy || running.stopping === true} onClick={() => setAskingStop(true)}>
                  {running.stopping ? 'Arrêt en cours' : 'Arrêter l’analyse'}
                </Button>
              ) : (
                <Button variant="primary" disabled={!canLaunch || queue.length === 0} onClick={() => setAsking({ id: null })}>
                  Tout analyser maintenant
                </Button>
              )}
            </Inline>
          }
        >
          {!view.can_run && <EmptyState title="Les analyses se lancent depuis le PC Windows qui pilote iRacing.">Ici, tu peux regarder tes courses et l’historique.</EmptyState>}
          {running && (
            <ProgressBar
              label={`Analyse en cours · ${raceLabel(running, now)}`}
              detail={
                running.stopping
                  ? 'arrêt en cours, iRacing se referme'
                  : [formatStep(running.step), `prête ${formatReadyIn(running.ready_at, new Date(view.generated_at))}`].filter(Boolean).join(' · ')
              }
              value={running.progress}
            />
          )}
          <DataTable<Queued>
            caption="Courses en attente d’analyse, dans l’ordre où elles passeront"
            columns={[
              { id: 'race', header: 'Course', cell: (row) => raceLabel(row, now) },
              { id: 'ready', header: 'Prête vers', numeric: true, cell: (row) => formatClock(row.ready_at) },
              {
                id: 'action',
                header: 'Action',
                end: true,
                cell: (row) => (
                  <Button disabled={!canLaunch} onClick={() => setAsking({ id: row.id })}>
                    Analyser
                  </Button>
                ),
              },
            ]}
            rows={queue}
            rowKey={(row) => row.id}
            empty={running ? 'Aucune autre course n’attend.' : 'Aucune course n’attend d’analyse.'}
          />
        </Card>
        <Card title="Analyse automatique" span={1}>
          <Checkbox label="Analyser chaque nuit" checked={auto.nightly} disabled={busy || !view.can_run} onChange={(nightly) => setAuto({ nightly })} />
          <Select label="Heure de lancement" options={launchOptions} value={auto.time} disabled={busy || !view.can_run || !auto.nightly} onChange={(time) => setAuto({ time })} />
          <Checkbox label="Éteindre le PC à la fin" checked={auto.shutdown} disabled={busy || !view.can_run} onChange={(shutdown) => setAuto({ shutdown })} />
          {auto.nightly ? (
            <Stat
              label="Prochaine analyse automatique"
              value={formatNextRun(auto.next_run, new Date(view.generated_at))}
              detail={waiting > 0 ? `${waiting} ${waiting > 1 ? 'courses prêtes' : 'course prête'} vers ${formatClock(auto.ready_at)}` : 'Aucune course n’attend'}
            />
          ) : (
            <Stat label="Prochaine analyse automatique" value="aucune" detail="Coche « Analyser chaque nuit » pour en programmer une." />
          )}
        </Card>
      </Grid>
      <Card
        title="Historique"
        action={
          <Button disabled={!canLaunch || view.resettable === 0} onClick={() => setAskingReset(true)}>
            Supprimer toutes les analyses
          </Button>
        }
      >
        <DataTable<Night>
          caption="Résultat de chaque nuit d’analyse"
          columns={[
            { id: 'night', header: 'Nuit', cell: (row) => formatNight(row.night) },
            {
              id: 'result',
              header: 'Résultat',
              wrap: true,
              cell: (row) => (
                <Stack>
                  {nightLines(row.races).map((line) => (
                    <span key={line.text}>
                      {line.failed && <Icon name="info" size={14} />} {line.text}
                    </span>
                  ))}
                </Stack>
              ),
            },
          ]}
          rows={view.history}
          rowKey={(row) => row.night}
          empty="Aucune analyse n’a encore eu lieu."
        />
      </Card>
      {askingStop && (
        <ConfirmDialog
          title="Arrêter l’analyse"
          confirmLabel="Arrêter"
          onCancel={() => setAskingStop(false)}
          onConfirm={() => {
            setAskingStop(false);
            void act('/api/analyses/stop', {});
          }}
        >
          L’étape en cours s’arrête proprement et iRacing se referme. La course revient dans « À analyser » et aucune autre ne démarre.
        </ConfirmDialog>
      )}
      {askingReset && (
        <ConfirmDialog
          title="Supprimer toutes les analyses"
          confirmLabel="Supprimer"
          challenge={{ question: RESET_QUESTION, accepts: isResetAnswer }}
          onCancel={() => setAskingReset(false)}
          onConfirm={(_, answer) => {
            setAskingReset(false);
            void act('/api/analyses/reset', { answer });
          }}
        >
          {resetText(view.resettable)}
        </ConfirmDialog>
      )}
      {asking && (
        <ConfirmDialog
          title={asking.id ? 'Analyser cette course' : `Analyser ${queue.length > 1 ? `les ${queue.length} courses` : 'la course'} en attente`}
          confirmLabel="Analyser"
          option="Éteindre le PC à la fin"
          onCancel={() => setAsking(null)}
          onConfirm={(shutdown) => {
            const id = asking.id;
            setAsking(null);
            void act('/api/analyses/run', id ? { id, shutdown } : { shutdown });
          }}
        >
          L’analyse démarre tout de suite, iRacing s’ouvre sur ce PC.
        </ConfirmDialog>
      )}
    </Stack>
  );
}
