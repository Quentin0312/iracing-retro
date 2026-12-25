// Page « Réglages », contenu validé par Quentin le 21/12 : vidéos, limites de l'analyse, dossiers et
// programmes, mes données (les déplacer, tout supprimer). En tête, ce qui manque sur ce PC pour analyser, s'il manque quelque chose. Ni seuil de détection ni caméra : toutes les
// vidéos doivent rester cohérentes entre elles. L'analyse de chaque nuit se règle dans Analyses.
// Un réglage s'applique dès qu'on le change, sans bouton Enregistrer.
import { useState } from 'react';
import { Button, Card, ConfirmDialog, DataTable, EmptyState, Fact, Facts, OfflineState, Grid, Inline, PageHeader, ProgressBar, Select, Stack } from '@/components';
import { isResetAnswer, RESET_QUESTION } from '@/lib/analyses';
import { postAction, usePc, useSettings, type ActionPath } from '@/lib/api';
import { nativeChooser } from '@/lib/choosePath';
import { moveDetail, moveSentence, numberOptions, PATH_LABELS, PATH_ORDER, PC_ITEMS, SOUND_OPTIONS, type NumberSetting, type PathSetting } from '@/lib/settings';

interface MoveCheck {
  target: string;
  size_gb: number;
  same_disk: boolean;
}

/** Les cartes de la page : un refus se lit dans celle où l'on a cliqué. */
type Place = 'pc' | 'videos' | 'limits' | 'data' | 'paths';
const NUMBER_PLACE: Record<NumberSetting, Place> = {
  frame_rate: 'videos',
  video_lead_s: 'videos',
  max_tries: 'limits',
  max_race_hours: 'limits',
  max_wait_hours: 'limits',
  min_free_gb: 'limits',
};

/** Un chemin à demander : celui d'un réglage, ou le nouveau dossier de mes données. */
type Asked = { id: PathSetting['id'] | 'data'; kind: PathSetting['kind']; title: string };

export function SettingsPage() {
  const { resource, reload } = useSettings();
  const pc = usePc();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<{ place: Place; message: string } | null>(null);
  const [typing, setTyping] = useState<Asked | null>(null);
  const [moving, setMoving] = useState<{ folder: string; check: MoveCheck } | null>(null);
  const [askingReset, setAskingReset] = useState(false);

  if (resource.status !== 'ready') {
    return (
      <>
        <PageHeader title="Réglages" />
        {resource.status === 'loading' ? (
          <EmptyState title="Chargement des réglages…" />
        ) : resource.kind === 'offline' ? (
          <OfflineState />
        ) : (
          <EmptyState title="Les réglages ne se lisent pas.">{resource.message}</EmptyState>
        )}
      </>
    );
  }
  const view = resource.data;
  const { values, move } = view;
  const locked = busy || view.analysis_running || move !== null;

  const act = async <T,>(place: Place, path: ActionPath, body: Record<string, unknown>): Promise<T | null> => {
    setBusy(true);
    setProblem(null);
    const result = await postAction<T>(path, body);
    if (!result.ok) setProblem({ place, message: result.message });
    setBusy(false);
    reload();
    pc.reload(); // un emplacement ou le choix du son peut avoir réglé ce qui manquait
    return result.ok ? result.data : null;
  };
  const save = (place: Place, id: string, value: string | number | null) => void act(place, '/api/settings', { id, value });

  const chosen = async (asked: Asked, path: string) => {
    if (asked.id !== 'data') {
      save('paths', asked.id, path);
      return;
    }
    const check = await act<MoveCheck>('data', '/api/settings/move/check', { folder: path });
    if (check) setMoving({ folder: path, check });
  };
  const ask = async (asked: Asked, current: string | null) => {
    const choose = nativeChooser();
    if (!choose) {
      setTyping(asked);
      return;
    }
    const path = await choose(asked.kind, current);
    if (path) await chosen(asked, path);
  };

  const number = (id: NumberSetting, label: string, disabled = locked) => (
    <Select label={label} options={numberOptions(id, values[id])} value={String(values[id])} disabled={disabled} onChange={(value) => save(NUMBER_PLACE[id], id, Number(value))} />
  );
  const refusal = (place: Place) => problem?.place === place && <EmptyState title="L’action n’a pas été faite.">{problem.message}</EmptyState>;
  const missing = pc.resource.status === 'ready' ? pc.resource.data.items.filter((item) => item.ok === false) : [];
  const paths = PATH_ORDER.flatMap((id) => view.paths.find((path) => path.id === id) ?? []);

  return (
    <Stack>
      <PageHeader title="Réglages" />
      {view.analysis_running && <EmptyState title="Analyse en cours : les réglages grisés se débloquent à la fin." />}
      {missing.length > 0 && (
        <Card title="Ce qui manque" info="Pour bien filmer et analyser une course sur ce PC.">
          {refusal('pc')}
          <Facts label="Ce qui manque sur ce PC">
            {missing.map(({ id }) => {
              const { label, use, url } = PC_ITEMS[id];
              return (
                <Fact key={id} icon="warning" tone="incident" name="Manque" detail={use}>
                  {label}
                  {url && <Button onClick={() => window.open(url)}>Installer</Button>}
                  {id === 'telemetry' && (
                    <Button disabled={locked} onClick={() => void act('pc', '/api/pc-check/telemetry', {})}>
                      Activer
                    </Button>
                  )}
                </Fact>
              );
            })}
          </Facts>
        </Card>
      )}
      <Grid columns={2}>
        <Card title="Vidéos" info="Images par seconde et son : pour les prochaines courses filmées.">
          {refusal('videos')}
          <Grid columns={2}>
            {number('frame_rate', 'Images par seconde')}
            <Select label="Son d’iRacing pendant le filmage" options={SOUND_OPTIONS} value={values.sound} disabled={locked} onChange={(sound) => save('videos', 'sound', sound)} />
            {number('video_lead_s', 'Vidéo de La semaine : départ avant l’événement', busy || move !== null)}
          </Grid>
        </Card>
        <Card
          title="Limites de l’analyse"
          info="Analyse trop longue : arrêtée, puis retentée une autre nuit. iRacing toujours ouvert après l’attente, ou disque trop plein : l’analyse s’arrête, rien n’est supprimé."
        >
          {refusal('limits')}
          <Grid columns={2}>
            {number('max_tries', 'Essais avant d’abandonner une course')}
            {number('max_race_hours', 'Temps d’analyse maximal par course')}
            {number('max_wait_hours', 'Attente si iRacing est ouvert')}
            {number('min_free_gb', 'Espace à garder libre sur le disque')}
          </Grid>
        </Card>
      </Grid>
      <Card
        title="Mes données"
        action={
          <Button disabled={locked} onClick={() => setAskingReset(true)}>
            Supprimer toutes les données
          </Button>
        }
      >
        {refusal('data')}
        {!move && view.move_error && <EmptyState title="Déplacement de mes données">{view.move_error}</EmptyState>}
        <DataTable
          caption="Le dossier de mes vidéos et de mes données"
          columns={[
            { id: 'path', header: 'Emplacement', wrap: true, cell: (row: { path: string }) => row.path },
            {
              id: 'action',
              header: 'Action',
              end: true,
              cell: (row) =>
                move ? (
                  <Button disabled={!move.can_cancel} onClick={() => void act('data', '/api/settings/move/cancel', {})}>
                    Annuler le déplacement
                  </Button>
                ) : (
                  <Button disabled={locked || view.data.locked} onClick={() => void ask({ id: 'data', kind: 'folder', title: 'Déplacer mes données' }, row.path)}>
                    Déplacer
                  </Button>
                ),
            },
          ]}
          rows={[view.data]}
          rowKey={(row) => row.path}
        />
        {move && <ProgressBar label={`Déplacement vers ${move.target}`} detail={moveDetail(move)} value={move.progress} />}
      </Card>
      <Card title="Dossiers et programmes" info="Trouvés tout seuls sur ce PC : à changer seulement si l’un d’eux est ailleurs.">
        {refusal('paths')}
        <DataTable<PathSetting>
          caption="Où se trouvent les dossiers et les programmes"
          columns={[
            { id: 'name', header: 'Élément', cell: (row) => PATH_LABELS[row.id] },
            { id: 'path', header: 'Emplacement', wrap: true, cell: (row) => (row.path === null ? 'introuvable' : row.exists ? row.path : `${row.path} (introuvable)`) },
            {
              id: 'action',
              header: 'Action',
              end: true,
              cell: (row) => (
                <Inline end>
                  {row.custom && (
                    <Button disabled={locked || row.locked} onClick={() => save('paths', row.id, null)}>
                      Remettre par défaut
                    </Button>
                  )}
                  <Button disabled={locked || row.locked} onClick={() => void ask({ id: row.id, kind: row.kind, title: PATH_LABELS[row.id] }, row.path)}>
                    Modifier
                  </Button>
                </Inline>
              ),
            },
          ]}
          rows={paths}
          rowKey={(row) => row.id}
        />
      </Card>
      {typing && (
        <ConfirmDialog
          title={typing.title}
          confirmLabel="Choisir"
          challenge={{ question: typing.kind === 'folder' ? 'Chemin complet du dossier' : 'Chemin complet du programme', accepts: (path) => path.trim() !== '' }}
          onCancel={() => setTyping(null)}
          onConfirm={(_, path) => {
            setTyping(null);
            void chosen(typing, path);
          }}
        />
      )}
      {moving && (
        <ConfirmDialog
          title="Déplacer mes données"
          confirmLabel="Déplacer"
          onCancel={() => setMoving(null)}
          onConfirm={() => {
            setMoving(null);
            void act('data', '/api/settings/move', { folder: moving.folder });
          }}
        >
          {moveSentence(moving.check)}
        </ConfirmDialog>
      )}
      {askingReset && (
        <ConfirmDialog
          title="Supprimer toutes les données"
          confirmLabel="Tout supprimer"
          challenge={{ question: RESET_QUESTION, accepts: isResetAnswer }}
          onCancel={() => setAskingReset(false)}
          onConfirm={(_, answer) => {
            setAskingReset(false);
            void act('data', '/api/analyses/reset', { answer });
          }}
        />
      )}
    </Stack>
  );
}
