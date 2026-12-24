// İki arka uç: canlı (vep serve / vite proxy) ve önizleme (snapshot JSON, salt okunur).
import type {
  Curves,
  GatesView,
  Poses,
  Mechanism,
  Xref,
  MechCompliance,
  MechLoads,
  MechSweep,
  MechView,
  Advice,
  Comparison,
  Derived,
  Evaluation,
  ParamRow,
  PendingChange,
  RevisionRow,
  ScenarioRow,
  Snapshot,
  Summary,
  Sweep,
  Units,
} from './types';

export interface NewScenario {
  name: string;
  description: string;
  author: string;
  copy_from: string | null;
}

export interface MechSweepReq {
  driver: string;
  start: number;
  stop: number;
  step: number;
  fixed?: Record<string, number>;
  mechanism?: Mechanism | null;
}

export interface MechLoadsReq {
  case: 'cornering' | 'braking' | 'bump' | 'custom';
  force?: number[];
  wheel_travel?: number;
  mechanism?: Mechanism | null;
}

export interface Backend {
  mode: 'live' | 'snapshot';
  project: string;
  summary(): Promise<Summary>;
  scenarios(): Promise<ScenarioRow[]>;
  parameters(units: Units, scenario: string): Promise<ParamRow[]>;
  revisions(units: Units): Promise<RevisionRow[]>;
  evaluate(units: Units, scenario: string): Promise<Evaluation>;
  compare(units: Units, scenarios: string[]): Promise<Comparison>;
  createScenario(s: NewScenario): Promise<ScenarioRow>;
  suggest(units: Units, scenario: string, requirement: string): Promise<Advice>;
  sweep(units: Units, scenario: string, param: string, range?: { lo?: number; hi?: number; points?: number }): Promise<Sweep>;
  /** ``baseRevision``: istemcinin gördüğü revizyon; arada başkası kaydettiyse sunucu 409 (stale) döner. */
  applyChanges(
    reason: string,
    author: string,
    scope: string,
    changes: PendingChange[],
    unlock?: boolean,
    baseRevision?: number,
  ): Promise<number | null>;
  gates(scenario: string): Promise<GatesView>;
  /** 3B görünüm verisi; ``overrides`` (SI) bekleyen değişiklikleri kaydetmeden önizler. */
  poses(scenario: string, overrides: Record<string, number | number[] | string>): Promise<Poses>;
  /** Bknz dizini: varlıklar arası ilişkiler (K-026). */
  xref(): Promise<Xref>;
  mechanism(axle: string, scenario: string): Promise<MechView>;
  mechanismCheck(axle: string, scenario: string, mechanism: Mechanism): Promise<MechView>;
  mechanismSweep(axle: string, scenario: string, req: MechSweepReq): Promise<MechSweep>;
  mechanismLoads(axle: string, scenario: string, req: MechLoadsReq): Promise<MechLoads>;
  mechanismCompliance(axle: string, scenario: string, req: MechLoadsReq): Promise<MechCompliance>;
  mechanismStiffnessPlaceholders(axle: string, scenario: string, mechanism: Mechanism | null): Promise<Mechanism>;
  mechanismSave(
    axle: string,
    mechanism: Mechanism | null,
    reason: string,
    author: string,
    base_revision?: number,
  ): Promise<{ changed: boolean; revision: number; view: MechView }>;
  lockGate(
    scenario: string,
    gate: string,
    author: string,
    note: string,
    baseRevision?: number,
  ): Promise<{ revision: number; accepted_warnings: string[] }>;
  unlockGate(
    scenario: string,
    gate: string,
    author: string,
    reason: string,
    baseRevision?: number,
  ): Promise<{ revision: number; opened: string[] }>;
  derived(units: Units, scenario: string): Promise<Derived>;
  /** Ön ve arka köşe kinematik eğrileri (birimden bağımsız: mm, derece). */
  curves(scenario: string): Promise<Curves>;
  /** Raporun adresi (yeni sekmede açılır). */
  reportUrl(units: Units, scenario: string, compare: string[], author: string): string;
}

/** Sunucu hatası. 409'da ``detail`` kilitli gate bilgisini taşır: {message, gates, cascade}. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly detail: unknown,
  ) {
    super(message);
  }
}

export interface LockedDetail {
  message: string;
  gates: string[];
  cascade: string[];
}

export const lockedDetail = (e: unknown): LockedDetail | null =>
  e instanceof ApiError && e.status === 409 && typeof e.detail === 'object' && e.detail !== null && 'gates' in e.detail
    ? (e.detail as LockedDetail)
    : null;

/** Proje arada başkası tarafından değiştirildi (409, stale). */
export const isStale = (e: unknown): boolean =>
  e instanceof ApiError && e.status === 409 && typeof e.detail === 'object' && e.detail !== null && 'stale' in e.detail;

export const isUnauthorized = (e: unknown): boolean => e instanceof ApiError && e.status === 401;

// ------------------------------------------------------------------ takım şifresi (K-018)
export const authApi = {
  status: () => fetch('auth/status').then((r) => json<{ enabled: boolean; authenticated: boolean }>(r)),
  login: (password: string) => post('auth/login', { password }).then((r) => json<{ authenticated: boolean }>(r)),
  logout: () => post('auth/logout', {}).then((r) => json<{ authenticated: boolean }>(r)),
};

async function json<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    let detail: unknown = null;
    try {
      const body = (await r.json()) as { detail?: unknown };
      detail = body.detail ?? null;
      if (typeof body.detail === 'string') msg = body.detail;
      else if (body.detail && typeof body.detail === 'object' && 'message' in body.detail)
        msg = String((body.detail as { message: unknown }).message);
      else if (body.detail) msg = JSON.stringify(body.detail);
    } catch {
      /* gövde JSON değil */
    }
    throw new ApiError(msg, r.status, detail);
  }
  return (await r.json()) as T;
}

const enc = (p: string) => p.split('/').map(encodeURIComponent).join('/');
const post = (url: string, body: unknown) =>
  fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

export function liveBackend(project: string): Backend {
  const pq = `project=${encodeURIComponent(project)}`;
  return {
    mode: 'live',
    project,
    summary: () => fetch(`view/summary?${pq}`).then((r) => json<Summary>(r)),
    xref: () => fetch('view/xref').then((r) => json<Xref>(r)),
    scenarios: () => fetch(`view/scenarios?${pq}`).then((r) => json<ScenarioRow[]>(r)),
    parameters: (units, scenario) =>
      fetch(`view/parameters?${pq}&units=${units}&scenario=${encodeURIComponent(scenario)}`).then((r) =>
        json<ParamRow[]>(r),
      ),
    revisions: (units) => fetch(`view/revisions?${pq}&units=${units}`).then((r) => json<RevisionRow[]>(r)),
    evaluate: (units, scenario) =>
      post('view/evaluate', { project, units, scenario, save: true }).then((r) => json<Evaluation>(r)),
    compare: (units, scenarios) => post('view/compare', { project, units, scenarios }).then((r) => json<Comparison>(r)),
    createScenario: (s) => post('view/scenarios', { project, ...s }).then((r) => json<ScenarioRow>(r)),
    suggest: (units, scenario, requirement) =>
      post('view/suggest', { project, units, scenario, requirement }).then((r) => json<Advice>(r)),
    sweep: (units, scenario, param, range = {}) =>
      post('view/sweep', { project, units, scenario, param, ...range }).then((r) => json<Sweep>(r)),
    derived: (units, scenario) =>
      fetch(`view/derived?${pq}&units=${units}&scenario=${encodeURIComponent(scenario)}`).then((r) => json<Derived>(r)),
    curves: (scenario) =>
      fetch(`view/curves?${pq}&scenario=${encodeURIComponent(scenario)}`).then((r) => json<Curves>(r)),
    reportUrl: (units, scenario, compare, author) =>
      `view/report?${pq}&units=${units}&scenario=${encodeURIComponent(scenario)}&compare=${compare
        .map(encodeURIComponent)
        .join(',')}&author=${encodeURIComponent(author)}`,
    gates: (scenario) => fetch(`view/gates?${pq}&scenario=${encodeURIComponent(scenario)}`).then((r) => json<GatesView>(r)),
    poses: (scenario, overrides) => post('view/poses', { project, scenario, overrides }).then((r) => json<Poses>(r)),
    mechanism: (axle, scenario) =>
      fetch(`view/mechanism?${pq}&axle=${axle}&scenario=${encodeURIComponent(scenario)}`).then((r) => json<MechView>(r)),
    mechanismCheck: (axle, scenario, mechanism) =>
      post('view/mechanism/check', { project, axle, scenario, mechanism }).then((r) => json<MechView>(r)),
    mechanismSweep: (axle, scenario, req) =>
      post('view/mechanism/sweep', { project, axle, scenario, ...req }).then((r) => json<MechSweep>(r)),
    mechanismLoads: (axle, scenario, req) =>
      post('view/mechanism/loads', { project, axle, scenario, ...req }).then((r) => json<MechLoads>(r)),
    mechanismCompliance: (axle, scenario, req) =>
      post('view/mechanism/compliance', { project, axle, scenario, ...req }).then((r) => json<MechCompliance>(r)),
    mechanismStiffnessPlaceholders: (axle, scenario, mechanism) =>
      post('view/mechanism/stiffness-placeholders', { project, axle, scenario, mechanism }).then((r) =>
        json<Mechanism>(r),
      ),
    mechanismSave: (axle, mechanism, reason, author, base_revision) =>
      post('view/mechanism/save', { project, axle, mechanism, reason, author, base_revision }).then((r) =>
        json<{ changed: boolean; revision: number; view: MechView }>(r),
      ),
    lockGate: (scenario, gate, author, note, base_revision) =>
      post('view/gates/lock', { project, scenario, gate, author, note, base_revision }).then((r) => json(r)),
    unlockGate: (scenario, gate, author, reason, base_revision) =>
      post('view/gates/unlock', { project, scenario, gate, author, reason, base_revision }).then((r) => json(r)),
    applyChanges: async (reason, author, scope, changes, unlock = false, base_revision) => {
      const r = await post(`projects/${enc(project)}/changes`, {
        reason,
        author,
        scope,
        unlock,
        base_revision,
        changes: changes.map((c) =>
          c.remove
            ? { param_id: c.id, remove: true, source: c.source }
            : { param_id: c.id, value: c.value, unit: c.unit, source: c.source, note: c.note },
        ),
      });
      const rev = await json<{ number?: number }>(r);
      return rev.number ?? null;
    },
  };
}

const READ_ONLY = 'Önizleme modunda değişiklik yapılamaz. Yerelde `vep serve` ile çalıştır.';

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
    xref: async () => {
      const x = pick('fs_engineering').xref;
      if (!x) throw new Error('Bu önizlemede Bknz dizini yok');
      return x;
    },
    scenarios: async () => pick('fs_engineering').scenarios ?? [],
    parameters: async (u) => pick(u).parameters,
    revisions: async (u) => pick(u).revisions,
    evaluate: async (u) => ({ analysis: pick(u).analysis, requirements: pick(u).requirements }),
    compare: async (u, ids) => {
      const c = pick(u).comparison;
      const idx = ids.map((id) => c.scenarios.findIndex((s) => s.id === id)).filter((i) => i >= 0);
      function sel<T>(xs: T[]): T[] {
        return idx.map((i) => xs[i]);
      }
      // Kaydedilmiş karşılaştırma bütün senaryoları içerir; fark bayrakları seçilen alt küme için yeniden hesaplanır.
      const same = (xs: unknown[]) => xs.every((x) => JSON.stringify(x) === JSON.stringify(xs[0]));
      return {
        scenarios: sel(c.scenarios),
        parameters: c.parameters
          .map((p) => ({ ...p, values: sel(p.values) }))
          .filter((p) => !same(p.values.map((v) => v.display_value))),
        requirements: c.requirements.map((r) => {
          const cells = sel(r.cells);
          return {
            ...r,
            cells,
            status_differs: !same(cells.map((x) => x.status)),
            value_differs: !same(cells.map((x) => x.status)) || !same(cells.map((x) => x.display_value)),
          };
        }),
        outputs: c.outputs.map((o) => {
          const values = sel(o.values);
          return { ...o, values, differs: !same(values) };
        }),
      };
    },
    createScenario: async () => {
      throw new Error(READ_ONLY);
    },
    reportUrl: () => 'report.html',
    poses: async () => {
      const x = pick('fs_engineering').poses;
      if (!x) throw new Error('Önizlemede 3B veri yok.');
      return x;
    },
    mechanism: async (axle) => {
      const x = pick('fs_engineering').mechanism?.[axle];
      if (!x) throw new Error('Önizlemede mekanizma verisi yok.');
      return x;
    },
    mechanismCheck: async () => {
      throw new Error(READ_ONLY);
    },
    mechanismSweep: async (axle, _scenario, req) => {
      const x = pick('fs_engineering').mechanism_sweeps?.[axle];
      if (!x || x.driver !== req.driver || req.mechanism)
        throw new Error('Önizlemede yalnız şablonun hazır tekerlek yolu süpürmesi var.');
      return x;
    },
    mechanismSave: async () => {
      throw new Error(READ_ONLY);
    },
    mechanismCompliance: async (axle, _scenario, req) => {
      const x = pick('fs_engineering').mechanism_compliance?.[axle]?.results[req.case];
      if (!x) throw new Error('Önizlemede yalnız yer tutucu sertliklerle hazır yük durumları var.');
      return x;
    },
    mechanismStiffnessPlaceholders: async (axle) => {
      const x = pick('fs_engineering').mechanism_compliance?.[axle]?.mechanism;
      if (!x) throw new Error('Önizlemede yer tutucu sertlik verisi yok.');
      return x;
    },
    mechanismLoads: async (axle, _scenario, req) => {
      const x = pick('fs_engineering').mechanism_loads?.[axle]?.[req.case];
      if (!x || req.mechanism) throw new Error('Önizlemede yalnız şablonun hazır yük durumları var.');
      return x;
    },
    gates: async () => {
      const g = pick('fs_engineering').gates;
      if (!g) throw new Error('Önizlemede gate verisi yok.');
      return g;
    },
    lockGate: async () => {
      throw new Error(READ_ONLY);
    },
    unlockGate: async () => {
      throw new Error(READ_ONLY);
    },
    derived: async (u) => pick(u).derived ?? { available: false, note: 'Önizlemede yok.', rows: [] },
    curves: async () => {
      const c = pick('fs_engineering').curves;
      if (!c) throw new Error('Önizlemede eğri yok.');
      return c;
    },
    suggest: async (u, _sc, req) => {
      const a = pick(u).advice?.[req];
      if (!a) throw new Error('Önizlemede yalnız kaydedilmiş öneriler var. Bu gereksinim için yerelde `vep serve` kullan.');
      return a;
    },
    sweep: async (u, _sc, param, range = {}) => {
      const w = pick(u).sweeps?.[param];
      if (!w || range.lo !== undefined || range.hi !== undefined || range.points !== undefined)
        throw new Error('Önizlemede yalnız birkaç parametrenin hazır taraması var (varsayılan aralıkla).');
      return w;
    },
    applyChanges: async () => {
      throw new Error(READ_ONLY);
    },
  };
}

/** Önce canlı sunucuyu dener; yoksa yanındaki snapshot dosyalarını yükler. */
// ------------------------------------------------------------------ çalışma alanı (proje yönetimi)
export interface ProjectInfo {
  path: string;
  name: string;
  revision: number;
  vehicle?: { name?: string; team?: string; season?: string; class?: string };
  parameters?: number;
  catalog?: number;
  placeholders?: number;
  scenarios?: number;
  tires?: string[];
  updated_at?: string;
}
export interface TireInfo {
  name: string;
  description: string;
}
export interface PlaceholderSet {
  id: string;
  name: string;
  note: string;
  params: string[];
}
/** Lastik dosyası: paketteki bir dosya ya da yüklenen dosyanın adı ve metni. */
export type TireChoice = { builtin: string } | { name: string; text: string };

export interface Workspace {
  projects(): Promise<ProjectInfo[]>;
  createProject(b: { name: string; vehicle: { season?: string; team?: string; class?: string } }): Promise<ProjectInfo>;
  importGatevd(b: {
    name: string;
    author: string;
    gatevd: unknown;
    tire: TireChoice | null;
  }): Promise<ProjectInfo & { report: { mapped: number; unmapped: number; warnings: string[] } }>;
  tires(): Promise<TireInfo[]>;
  placeholderSets(): Promise<PlaceholderSet[]>;
  addTire(project: string, author: string, tire: TireChoice, unlock?: boolean): Promise<{ revision: number | null }>;
  fillPlaceholders(
    project: string,
    set: string,
    author: string,
    unlock?: boolean,
  ): Promise<{ added: string[]; kept: string[]; revision: number }>;
}

export const liveWorkspace: Workspace = {
  projects: () => fetch('projects').then((r) => json<ProjectInfo[]>(r)),
  createProject: (b) => post('projects', b).then((r) => json<ProjectInfo>(r)),
  importGatevd: (b) => post('projects/import-gatevd', b).then((r) => json(r)),
  tires: () => fetch('tires').then((r) => json<TireInfo[]>(r)),
  placeholderSets: () => fetch('placeholder-sets').then((r) => json<PlaceholderSet[]>(r)),
  addTire: (project, author, tire, unlock = false) =>
    post('view/tire', { project, author, assign: true, unlock, ...tire }).then((r) => json(r)),
  fillPlaceholders: (project, set, author, unlock = false) =>
    post('view/placeholders', { project, set, author, unlock }).then((r) => json(r)),
};

const PROJECT_KEY = 'vep.project';

/** Açılacak proje: adresteki ?project=, sonra son açılan, sonra listedeki ilk. */
export function pickProject(list: ProjectInfo[], last: string | null): ProjectInfo | undefined {
  const want = new URLSearchParams(window.location.search).get('project');
  return list.find((x) => x.path === want) ?? list.find((x) => x.path === last) ?? list[0];
}

export interface Connection {
  backend: Backend | null;
  workspace: Workspace | null;
  projects: ProjectInfo[];
  /** Sunucu takım şifresi istiyor ve oturum yok. */
  needsLogin?: boolean;
  /** Sunucuda takım şifresi açık (çıkış düğmesi gösterilir). */
  authEnabled?: boolean;
}

export async function connect(lastProject: string | null = null): Promise<Connection> {
  try {
    const h = await fetch('health', { signal: AbortSignal.timeout(1500) });
    if (h.ok && (h.headers.get('content-type') ?? '').includes('json')) {
      const a = await authApi.status().catch(() => ({ enabled: false, authenticated: true }));
      if (a.enabled && !a.authenticated)
        return { backend: null, workspace: null, projects: [], needsLogin: true, authEnabled: true };
      const list = await liveWorkspace.projects();
      const p = pickProject(list, lastProject);
      // Proje yoksa da bağlıyız: arayüz Projeler sayfasını açar, proje oradan oluşturulur.
      return { backend: p ? liveBackend(p.path) : null, workspace: liveWorkspace, projects: list, authEnabled: a.enabled };
    }
  } catch {
    /* sunucu yok: önizleme */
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
  return { backend: snapshotBackend(snaps), workspace: null, projects: [] };
}

export { PROJECT_KEY };
