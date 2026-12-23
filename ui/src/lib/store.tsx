import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import {
  connect,
  liveBackend,
  PROJECT_KEY,
  type Backend,
  type NewScenario,
  type ProjectInfo,
  type Workspace,
} from './api';
import type { Evaluation, GatesView, ParamRow, PendingChange, RevisionRow, ScenarioRow, Summary, Units } from './types';

interface State {
  backend: Backend | null;
  /** Yerel sunucuda proje yönetimi; önizlemede null. */
  workspace: Workspace | null;
  projects: ProjectInfo[];
  /** Bağlantı denemesi bitti mi (proje yoksa backend null kalır). */
  connected: boolean;
  openProject: (path: string) => void;
  refreshProjects: () => Promise<ProjectInfo[]>;
  /** Açık projeyi sunucudan yeniden yükle (dışarıdan değiştiyse). */
  reload: () => Promise<void>;
  error: string | null;
  busy: string | null;
  units: Units;
  scenario: string;
  scenarios: ScenarioRow[];
  summary: Summary | null;
  params: ParamRow[];
  evaluation: Evaluation | null;
  revisions: RevisionRow[];
  pending: PendingChange[];
  /** Gate durumları (kilitli, kullanılabilir, kilitlenebilir); önizlemede kaydedilmiş hâli. */
  gates: GatesView | null;
  lockGate: (gate: string, author: string, note: string) => Promise<boolean>;
  unlockGate: (gate: string, author: string, reason: string) => Promise<boolean>;
  setUnits: (u: Units) => void;
  setScenario: (id: string) => void;
  createScenario: (s: NewScenario) => Promise<void>;
  evaluate: () => Promise<void>;
  stage: (c: PendingChange) => void;
  unstage: (id: string) => void;
  clearPending: () => void;
  /** Bekleyenleri tek revizyonla kaydeder; ``unlock`` kilitli gate'lerin kilidini (ve bağlılarını) açar. */
  apply: (reason: string, author: string, unlock?: boolean) => Promise<void>;
  dismissError: () => void;
}

const Ctx = createContext<State | null>(null);

export const useStore = (): State => {
  const s = useContext(Ctx);
  if (!s) throw new Error('StoreProvider yok');
  return s;
};

export const storage = {
  get(k: string): string | null {
    try {
      return window.localStorage.getItem(k);
    } catch {
      return null;
    }
  },
  set(k: string, v: string) {
    try {
      window.localStorage.setItem(k, v);
    } catch {
      /* depolama yok */
    }
  },
};

export function StoreProvider({
  children,
  backend: injected,
  workspace: injectedWs,
}: {
  children: ReactNode;
  backend?: Backend;
  /** Testler için: sahte çalışma alanı. */
  workspace?: Workspace;
}) {
  const [backend, setBackend] = useState<Backend | null>(injected ?? null);
  const [workspace, setWorkspace] = useState<Workspace | null>(injectedWs ?? null);
  const [projects, setProjects] = useState<ProjectInfo[]>([]);
  const [connected, setConnected] = useState(!!injected);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>('Bağlanıyor');
  const [units, setUnitsState] = useState<Units>((storage.get('vep.units') as Units) || 'fs_engineering');
  const [scenario, setScenarioState] = useState('base');
  const [scenarios, setScenarios] = useState<ScenarioRow[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [params, setParams] = useState<ParamRow[]>([]);
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const [revisions, setRevisions] = useState<RevisionRow[]>([]);
  const [pending, setPending] = useState<PendingChange[]>([]);
  const [gates, setGates] = useState<GatesView | null>(null);

  useEffect(() => {
    if (injected) return;
    connect(storage.get(PROJECT_KEY))
      .then((c) => {
        setBackend(c.backend);
        setWorkspace(c.workspace);
        setProjects(c.projects);
        setConnected(true);
        if (c.backend?.mode === 'live') storage.set(PROJECT_KEY, c.backend.project);
        if (!c.backend) setBusy(null);
      })
      .catch((e: Error) => {
        setError(e.message);
        setBusy(null);
      });
  }, [injected]);

  const load = useCallback(async (b: Backend, u: Units, sc: string) => {
    setBusy('Analiz çalışıyor');
    try {
      const [s, scs, p, ev, r] = await Promise.all([
        b.summary(),
        b.scenarios(),
        b.parameters(u, sc),
        b.evaluate(u, sc),
        b.revisions(u),
      ]);
      setSummary(s);
      setScenarios(scs);
      setParams(p);
      setEvaluation(ev);
      setRevisions(r);
      setGates(await b.gates(sc).catch(() => null));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }, []);

  useEffect(() => {
    if (backend) void load(backend, units, scenario);
  }, [backend, units, scenario, load]);

  const value = useMemo<State>(
    () => ({
      backend,
      workspace,
      projects,
      connected,
      openProject: (path) => {
        storage.set(PROJECT_KEY, path);
        setPending([]);
        setScenarioState('base');
        setEvaluation(null);
        setGates(null);
        setBackend(liveBackend(path));
      },
      refreshProjects: async () => {
        if (!workspace) return [];
        const list = await workspace.projects();
        setProjects(list);
        return list;
      },
      reload: async () => {
        if (backend) await load(backend, units, scenario);
      },
      error,
      busy,
      units,
      scenario,
      scenarios,
      summary,
      params,
      evaluation,
      revisions,
      pending,
      gates,
      lockGate: async (gate, author, note) => {
        if (!backend) return false;
        setBusy(`${gate} kilitleniyor`);
        try {
          await backend.lockGate(scenario, gate, author, note);
          await load(backend, units, scenario);
          return true;
        } catch (e) {
          setError((e as Error).message);
          setBusy(null);
          return false;
        }
      },
      unlockGate: async (gate, author, reason) => {
        if (!backend) return false;
        setBusy(`${gate} kilidi açılıyor`);
        try {
          await backend.unlockGate(scenario, gate, author, reason);
          await load(backend, units, scenario);
          return true;
        } catch (e) {
          setError((e as Error).message);
          setBusy(null);
          return false;
        }
      },
      setUnits: (u) => {
        storage.set('vep.units', u);
        setPending([]);
        setUnitsState(u);
      },
      setScenario: (id) => {
        setPending([]);
        setScenarioState(id);
      },
      createScenario: async (s) => {
        if (!backend) return;
        setBusy('Senaryo oluşturuluyor');
        try {
          const row = await backend.createScenario(s);
          setPending([]);
          setScenarioState(row.id);
        } catch (e) {
          setError((e as Error).message);
          setBusy(null);
        }
      },
      evaluate: async () => {
        if (!backend) return;
        setBusy('Analiz çalışıyor');
        try {
          setEvaluation(await backend.evaluate(units, scenario));
        } catch (e) {
          setError((e as Error).message);
        } finally {
          setBusy(null);
        }
      },
      stage: (c) => setPending((p) => [...p.filter((x) => x.id !== c.id), c]),
      unstage: (id) => setPending((p) => p.filter((x) => x.id !== id)),
      clearPending: () => setPending([]),
      apply: async (reason, author, unlock = false) => {
        if (!backend) return;
        setBusy('Değişiklikler kaydediliyor');
        try {
          await backend.applyChanges(reason, author, scenario, pending, unlock);
          setPending([]);
          await load(backend, units, scenario);
        } catch (e) {
          setError((e as Error).message);
          setBusy(null);
        }
      },
      dismissError: () => setError(null),
    }),
    [
      backend,
      workspace,
      projects,
      connected,
      error,
      busy,
      units,
      scenario,
      scenarios,
      summary,
      params,
      evaluation,
      revisions,
      pending,
      gates,
      load,
    ],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
