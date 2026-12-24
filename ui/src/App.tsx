import { AlertTriangle, BookOpenCheck, Columns3, FileText, FolderOpen, Gauge, History, LayoutGrid, ListChecks, Loader2, Play, Plus, Search, SlidersHorizontal, Workflow, X } from 'lucide-react';
import { lazy, Suspense, useState, type ReactNode } from 'react';

import { Badge, Button, cn, Segmented } from './components/ui';
import { XrefProvider, useXref } from './components/Bknz';
import LoginScreen from './components/LoginScreen';
import NewScenarioDialog from './components/NewScenarioDialog';
import { go, useRoute, type Page } from './lib/router';
import { storage, useStore } from './lib/store';
import Compare from './pages/Compare';
import Overview from './pages/Overview';
import Gates from './pages/Gates';
import Parameters from './pages/Parameters';
import Projects from './pages/Projects';
import Requirements from './pages/Requirements';
import Revisions from './pages/Revisions';

const Results = lazy(() => import('./pages/Results'));
const MechanismPage = lazy(() => import('./pages/Mechanism'));

const NAV: { page: Page; label: string; icon: ReactNode }[] = [
  { page: 'projects', label: 'Projeler', icon: <FolderOpen className="size-4" /> },
  { page: 'overview', label: 'Genel bakış', icon: <LayoutGrid className="size-4" /> },
  { page: 'gates', label: 'Gate akışı', icon: <ListChecks className="size-4" /> },
  { page: 'requirements', label: 'Gereksinimler', icon: <BookOpenCheck className="size-4" /> },
  { page: 'parameters', label: 'Parametreler', icon: <SlidersHorizontal className="size-4" /> },
  { page: 'mechanism', label: 'Mekanizma', icon: <Workflow className="size-4" /> },
  { page: 'results', label: 'Hesap sonuçları', icon: <Gauge className="size-4" /> },
  { page: 'compare', label: 'Senaryo karşılaştırma', icon: <Columns3 className="size-4" /> },
  { page: 'revisions', label: 'Revizyonlar', icon: <History className="size-4" /> },
];

export default function App() {
  return (
    <XrefProvider>
      <Shell />
    </XrefProvider>
  );
}

function Shell() {
  const st = useStore();
  const xref = useXref();
  const route = useRoute();
  const c = st.evaluation?.requirements.counts;
  const live = st.backend?.mode === 'live';
  const noProject = st.connected && !st.backend;
  const page: Page = noProject ? 'projects' : route.page;
  const [newOpen, setNewOpen] = useState(false);
  const scName = st.scenarios.find((x) => x.id === st.scenario)?.name ?? 'Temel';

  if (st.needsLogin) return <LoginScreen />;

  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-line bg-panel md:flex">
        <div className="px-5 pt-5 pb-4">
          <div className="text-[11px] font-semibold tracking-[0.14em] text-fg-3 uppercase">KOU Formula</div>
          <div className="mt-0.5 text-sm font-semibold">Vehicle Engineering Platform</div>
        </div>
        <nav className="flex-1 space-y-0.5 px-3">
          {NAV.map((n) => (
            <button
              key={n.page}
              onClick={() => go(n.page)}
              className={cn(
                'flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-fg-2 hover:bg-panel-2',
                page === n.page && 'bg-accent-soft font-medium text-accent hover:bg-accent-soft',
              )}
            >
              {n.icon}
              <span className="flex-1 text-left">{n.label}</span>
              {n.page === 'requirements' && c && c.fail + c.warn + c.not_evaluated > 0 && (
                <span className="flex gap-1">
                  {c.fail > 0 && <Badge tone="fail">{c.fail}</Badge>}
                  {c.warn > 0 && <Badge tone="warn">{c.warn}</Badge>}
                </span>
              )}
              {n.page === 'parameters' && st.pending.length > 0 && <Badge tone="accent">{st.pending.length}</Badge>}
              {n.page === 'gates' && st.gates && (
                <span className="num text-[11px] text-fg-3">
                  {st.gates.locked.length}/{st.gates.gates.length}
                </span>
              )}
            </button>
          ))}
        </nav>
        <div className="space-y-1 border-t border-line px-5 py-4 text-xs text-fg-3">
          {st.summary && (
            <>
              <button className="font-medium text-fg-2 hover:text-accent" onClick={() => go('projects')} title="Projeler">
                {st.summary.name}
              </button>
              <div>Revizyon {st.summary.revision}</div>
            </>
          )}
          <div>{live || st.workspace ? 'Sunucuya bağlı' : 'Önizleme (salt okunur)'}</div>
          {st.authEnabled && (
            <button className="hover:text-accent" onClick={() => void st.logout()}>
              Çıkış
            </button>
          )}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center gap-3 border-b border-line bg-panel px-4 py-2.5 md:px-6">
          <select
            className="h-8 rounded-lg border border-line bg-panel px-2 text-sm md:hidden"
            value={route.page}
            onChange={(e) => go(e.target.value as Page)}
          >
            {NAV.map((n) => (
              <option key={n.page} value={n.page}>
                {n.label}
              </option>
            ))}
          </select>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-semibold">
              {st.summary?.name ?? (st.connected && !st.backend ? 'Proje açık değil' : '…')}
              {st.scenario !== 'base' && <Badge tone="accent" className="ml-2 align-middle">{scName}</Badge>}
              <span className="ml-2 font-normal text-fg-3">
                {NAV.find((n) => n.page === page)?.label}
              </span>
            </div>
          </div>
          {st.busy && (
            <span className="flex items-center gap-1.5 text-xs text-fg-3">
              <Loader2 className="size-3.5 animate-spin" />
              {st.busy}
            </span>
          )}
          <div className="flex items-center gap-1">
            <select
              aria-label="Senaryo"
              value={st.scenario}
              onChange={(e) => st.setScenario(e.target.value)}
              disabled={!live}
              title={live ? 'Parametreler, analiz ve değişiklikler bu senaryoda' : 'Önizlemede yalnız temel set'}
              className="h-8 max-w-48 rounded-lg border border-line bg-panel px-2 text-sm disabled:opacity-60"
            >
              {(st.scenarios.length ? st.scenarios : [{ id: 'base', name: 'Temel' }]).map((x) => (
                <option key={x.id} value={x.id}>
                  {x.id === 'base' ? 'Temel set' : `Senaryo: ${x.name}`}
                </option>
              ))}
            </select>
            <Button size="sm" variant="ghost" onClick={() => setNewOpen(true)} disabled={!live} aria-label="Yeni senaryo" title="Yeni senaryo">
              <Plus className="size-4" />
            </Button>
          </div>
          <Button
            size="sm"
            variant="ghost"
            disabled={!st.backend}
            onClick={xref.openSearch}
            title="Parametre, gereksinim, çıktı, modül ve gate ara; ilişkilerini Bknz panelinde gör (Ctrl+K)"
          >
            <Search className="size-3.5" /> Ara
            <kbd className="ml-1 hidden rounded border border-line px-1 text-[10px] text-fg-3 lg:inline">Ctrl K</kbd>
          </Button>
          <Segmented
            value={st.units}
            onChange={st.setUnits}
            options={[
              { value: 'fs_engineering', label: 'FS birimleri' },
              { value: 'si', label: 'SI' },
            ]}
          />
          <Button
            size="sm"
            variant="ghost"
            disabled={!st.backend}
            title="Yazdırılabilir mühendislik raporu: gereksinimler, senaryolar, uygun aralıklar, modüller, parametreler"
            onClick={() => {
              if (!st.backend) return;
              const others = st.scenarios.map((x) => x.id).filter((x) => x !== st.scenario).slice(0, 5);
              window.open(st.backend.reportUrl(st.units, st.scenario, others, storage.get('vep.author') ?? ''), '_blank');
            }}
          >
            <FileText className="size-3.5" /> Rapor
          </Button>
          <Button size="sm" variant="primary" onClick={() => void st.evaluate()} disabled={!live || !!st.busy} title={live ? '' : 'Önizlemede analiz çalıştırılamaz'}>
            <Play className="size-3.5" /> Analizi çalıştır
          </Button>
        </header>

        {!live && st.backend && (
          <div className="border-b border-line bg-info-soft px-4 py-2 text-xs text-info md:px-6">
            Önizleme: FS07C projesinin kaydedilmiş bir analizi gösteriliyor. Parametre değiştirip yeniden hesaplamak için
            projeyi yerelde <code className="font-mono">vep serve</code> ile aç.
          </div>
        )}
        {st.error && (
          <div className="flex items-start gap-2 border-b border-line bg-fail-soft px-4 py-2 text-sm text-fail md:px-6">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" />
            <span className="flex-1">{st.error}</span>
            <button onClick={st.dismissError} aria-label="Kapat">
              <X className="size-4" />
            </button>
          </div>
        )}

        {newOpen && <NewScenarioDialog onClose={() => setNewOpen(false)} />}
        <main className="min-h-0 flex-1 overflow-auto">
          <div className="mx-auto max-w-[1400px] p-4 md:p-6">
            {page === 'projects' ? (
              <Projects />
            ) : !st.evaluation ? (
              <div className="py-24 text-center text-sm text-fg-3">{st.error ? '' : 'Yükleniyor…'}</div>
            ) : (
              <>
                {route.page === 'overview' && <Overview />}
                {route.page === 'gates' && <Gates route={route} />}
                {route.page === 'requirements' && <Requirements route={route} />}
                {route.page === 'mechanism' && (
                  <Suspense fallback={<div className="py-24 text-center text-sm text-fg-3">Yükleniyor…</div>}>
                    <MechanismPage route={route} />
                  </Suspense>
                )}
                {route.page === 'parameters' && <Parameters route={route} />}
                {route.page === 'results' && (
                  <Suspense fallback={<div className="py-24 text-center text-sm text-fg-3">Yükleniyor…</div>}>
                    <Results route={route} />
                  </Suspense>
                )}
                {route.page === 'compare' && <Compare />}
                {route.page === 'revisions' && <Revisions />}
              </>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
