// İki arka uç: canlı (vep serve / vite proxy) ve önizleme (snapshot JSON, salt okunur).
import type { Evaluation, ParamRow, PendingChange, RevisionRow, Snapshot, Summary, Units } from './types';

export interface Backend {
  mode: 'live' | 'snapshot';
  project: string;
  summary(): Promise<Summary>;
  parameters(units: Units): Promise<ParamRow[]>;
  revisions(units: Units): Promise<RevisionRow[]>;
  evaluate(units: Units): Promise<Evaluation>;
  applyChanges(reason: string, author: string, changes: PendingChange[]): Promise<number | null>;
}

async function json<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try {
      const body = (await r.json()) as { detail?: unknown };
      if (body.detail) msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* gövde JSON değil */
    }
    throw new Error(msg);
  }
  return (await r.json()) as T;
}

const enc = (p: string) => p.split('/').map(encodeURIComponent).join('/');

export function liveBackend(project: string): Backend {
  const base = `projects/${enc(project)}`;
  const pq = `project=${encodeURIComponent(project)}`;
  return {
    mode: 'live',
    project,
    summary: () => fetch(`view/summary?${pq}`).then((r) => json<Summary>(r)),
    parameters: (units) => fetch(`view/parameters?${pq}&units=${units}`).then((r) => json<ParamRow[]>(r)),
    revisions: (units) => fetch(`view/revisions?${pq}&units=${units}`).then((r) => json<RevisionRow[]>(r)),
    evaluate: (units) =>
      fetch('view/evaluate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project, units, save: true }),
      }).then((r) => json<Evaluation>(r)),
    applyChanges: async (reason, author, changes) => {
      const r = await fetch(`${base}/changes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          reason,
          author,
          changes: changes.map((c) => ({ param_id: c.id, value: c.value, unit: c.unit, source: c.source, note: c.note })),
        }),
      });
      const rev = await json<{ number?: number; revision?: null }>(r);
      return rev.number ?? null;
    },
  };
}

export function snapshotBackend(snaps: Partial<Record<Units, Snapshot>>): Backend {
  const pick = (u: Units): Snapshot => {
    const s = snaps[u] ?? snaps.fs_engineering ?? snaps.si;
    if (!s) throw new Error('Önizleme verisi yok');
    return s;
  };
  return {
    mode: 'snapshot',
    project: pick('fs_engineering').summary.name,
    summary: async () => pick('fs_engineering').summary,
    parameters: async (u) => pick(u).parameters,
    revisions: async (u) => pick(u).revisions,
    evaluate: async (u) => ({ analysis: pick(u).analysis, requirements: pick(u).requirements }),
    applyChanges: async () => {
      throw new Error('Önizleme modunda değişiklik yapılamaz. Yerelde `vep serve` ile çalıştır.');
    },
  };
}

/** Önce canlı sunucuyu dener; yoksa yanındaki snapshot dosyalarını yükler. */
export async function connect(): Promise<Backend> {
  const params = new URLSearchParams(window.location.search);
  try {
    const h = await fetch('health', { signal: AbortSignal.timeout(1500) });
    if (h.ok && (h.headers.get('content-type') ?? '').includes('json')) {
      const list = await json<{ path: string; name: string }[]>(await fetch('projects'));
      const want = params.get('project');
      const p = list.find((x) => x.path === want) ?? list[0];
      if (!p) throw new Error('Çalışma alanında proje yok. `vep import-gatevd` ile bir proje oluştur.');
      return liveBackend(p.path);
    }
  } catch (e) {
    if (e instanceof Error && e.message.startsWith('Çalışma alanında')) throw e;
  }
  const snaps: Partial<Record<Units, Snapshot>> = {};
  for (const [u, f] of [
    ['fs_engineering', 'snapshot.json'],
    ['si', 'snapshot_si.json'],
  ] as const) {
    try {
      const r = await fetch(f);
      if (r.ok) snaps[u] = (await r.json()) as Snapshot;
    } catch {
      /* dosya yok */
    }
  }
  if (!snaps.fs_engineering && !snaps.si)
    throw new Error('Sunucuya ulaşılamadı ve önizleme verisi yok. `vep serve --workspace <klasör>` ile başlat.');
  return snapshotBackend(snaps);
}
