import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { connect, type Backend } from './api';
import type { Evaluation, ParamRow, PendingChange, RevisionRow, Summary, Units } from './types';

interface State {
  backend: Backend | null;
  error: string | null;
  busy: string | null;
  units: Units;
  summary: Summary | null;
  params: ParamRow[];
  evaluation: Evaluation | null;
  revisions: RevisionRow[];
  pending: PendingChange[];
  setUnits: (u: Units) => void;
  evaluate: () => Promise<void>;
  stage: (c: PendingChange) => void;
  unstage: (id: string) => void;
  clearPending: () => void;
  apply: (reason: string, author: string) => Promise<void>;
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

export function StoreProvider({ children, backend: injected }: { children: ReactNode; backend?: Backend }) {
  const [backend, setBackend] = useState<Backend | null>(injected ?? null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>('Bağlanıyor');
  const [units, setUnitsState] = useState<Units>((storage.get('vep.units') as Units) || 'fs_engineering');
  const [summary, setSummary] = useState<Summary | null>(null);
  const [params, setParams] = useState<ParamRow[]>([]);
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const [revisions, setRevisions] = useState<RevisionRow[]>([]);
  const [pending, setPending] = useState<PendingChange[]>([]);

  useEffect(() => {
    if (injected) return;
    connect()
      .then(setBackend)
      .catch((e: Error) => {
        setError(e.message);
        setBusy(null);
      });
  }, [injected]);

  const load = useCallback(
    async (b: Backend, u: Units) => {
      setBusy('Analiz çalışıyor');
      try {
        const [s, p, ev, r] = await Promise.all([b.summary(), b.parameters(u), b.evaluate(u), b.revisions(u)]);
        setSummary(s);
        setParams(p);
        setEvaluation(ev);
        setRevisions(r);
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setBusy(null);
      }
    },
    [],
  );

  useEffect(() => {
    if (backend) void load(backend, units);
  }, [backend, units, load]);

  const value = useMemo<State>(
    () => ({
      backend,
      error,
      busy,
      units,
      summary,
      params,
      evaluation,
      revisions,
      pending,
      setUnits: (u) => {
        storage.set('vep.units', u);
        setPending([]);
        setUnitsState(u);
      },
      evaluate: async () => {
        if (!backend) return;
        setBusy('Analiz çalışıyor');
        try {
          setEvaluation(await backend.evaluate(units));
        } catch (e) {
          setError((e as Error).message);
        } finally {
          setBusy(null);
        }
      },
      stage: (c) => setPending((p) => [...p.filter((x) => x.id !== c.id), c]),
      unstage: (id) => setPending((p) => p.filter((x) => x.id !== id)),
      clearPending: () => setPending([]),
      apply: async (reason, author) => {
        if (!backend) return;
        setBusy('Değişiklikler kaydediliyor');
        try {
          await backend.applyChanges(reason, author, pending);
          setPending([]);
          await load(backend, units);
        } catch (e) {
          setError((e as Error).message);
          setBusy(null);
        }
      },
      dismissError: () => setError(null),
    }),
    [backend, error, busy, units, summary, params, evaluation, revisions, pending, load],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
