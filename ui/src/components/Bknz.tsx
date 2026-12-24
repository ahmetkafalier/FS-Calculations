// Bknz (bakınız): her varlığın ilişkili olduğu varlıklar ve genel arama (K-026).
import { ArrowLeft, ArrowRight, BookOpen, Search, X } from 'lucide-react';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

import { STATUS, fmtValue } from '../lib/format';
import { go, type Page } from '../lib/router';
import { useStore } from '../lib/store';
import type { Xref, XrefKind, XrefNode } from '../lib/types';
import { Badge, Button, cn, DOT } from './ui';

const KIND_TONE: Record<XrefKind, string> = {
  param: 'accent',
  output: 'info',
  module: 'muted',
  req: 'warn',
  gate: 'pass',
  mech: 'ne',
};
const KIND_ORDER: XrefKind[] = ['param', 'req', 'output', 'module', 'gate', 'mech'];
const GROUP_LIMIT = 12;

interface XrefApi {
  index: Xref | null;
  error: string | null;
  /** Bknz panelinde açar (``tür:anahtar``). */
  open: (id: string) => void;
  openSearch: () => void;
}
const Ctx = createContext<XrefApi | null>(null);

export function useXref(): XrefApi {
  const c = useContext(Ctx);
  if (!c) throw new Error('XrefProvider eksik');
  return c;
}

/** Türkçe harfleri ve aksanları sadeleştirir: "Ön iz genişliği" → "on iz genisligi". */
export function fold(s: string): string {
  return s
    .toLocaleLowerCase('tr-TR')
    .replace(/ı/g, 'i')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');
}

/** Her kelimesi başlıkta, kimlikte ya da açıklamada geçen düğümler; kimlik/başlık başında eşleşen önde. */
export function searchXref(x: Xref, query: string, kind: XrefKind | '' = '', limit = 60): [string, XrefNode][] {
  const phrase = fold(query).trim();
  const words = phrase.split(/[\s.]+/).filter(Boolean);
  if (!words.length) return [];
  const hits: [number, string, XrefNode][] = [];
  for (const [id, n] of Object.entries(x.nodes)) {
    if (kind && n.kind !== kind) continue;
    const head = fold(`${n.key} ${n.title}`);
    const all = `${head} ${fold(n.sub)}`;
    if (!words.every((w) => all.includes(w))) continue;
    // kelime başında eşleşme, başlıkta tam ifade ve türü sırası öne alır
    const tokens = head.split(/[^a-z0-9]+/);
    let score = KIND_ORDER.indexOf(n.kind);
    score -= 10 * words.filter((w) => tokens.some((t) => t.startsWith(w))).length;
    if (words.every((w) => head.includes(w))) score -= 5;
    if (fold(n.title).includes(phrase)) score -= 30;
    hits.push([score, id, n]);
  }
  hits.sort((a, b) => a[0] - b[0] || a[2].title.localeCompare(b[2].title, 'tr'));
  return hits.slice(0, limit).map(([, id, n]) => [id, n]);
}

export function XrefProvider({ children }: { children: ReactNode }) {
  const st = useStore();
  const [index, setIndex] = useState<Xref | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stack, setStack] = useState<string[]>([]);
  const [searching, setSearching] = useState(false);
  const loading = useRef(false);

  const ensure = useCallback(() => {
    if (index || loading.current || !st.backend) return;
    loading.current = true;
    st.backend
      .xref()
      .then(setIndex)
      .catch((e: Error) => setError(e.message))
      .finally(() => (loading.current = false));
  }, [index, st.backend]);
  useEffect(() => {
    setIndex(null);
    setError(null);
    setStack([]);
  }, [st.backend]);

  const open = useCallback(
    (id: string) => {
      ensure();
      setSearching(false);
      setStack((s) => (s[s.length - 1] === id ? s : [...s, id]));
    },
    [ensure],
  );
  const openSearch = useCallback(() => {
    ensure();
    setSearching(true);
  }, [ensure]);

  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openSearch();
      }
    };
    window.addEventListener('keydown', f);
    return () => window.removeEventListener('keydown', f);
  }, [openSearch]);

  const api = useMemo(() => ({ index, error, open, openSearch }), [index, error, open, openSearch]);
  return (
    <Ctx.Provider value={api}>
      {children}
      {searching && <SearchPalette onClose={() => setSearching(false)} />}
      {stack.length > 0 && (
        <BknzPanel
          id={stack[stack.length - 1]}
          canBack={stack.length > 1}
          onBack={() => setStack((s) => s.slice(0, -1))}
          onClose={() => setStack([])}
        />
      )}
    </Ctx.Provider>
  );
}

/** Satır içi "Bknz." düğmesi. */
export function Bknz({ id, className, label = 'Bknz.' }: { id: string; className?: string; label?: string }) {
  const x = useXref();
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        x.open(id);
      }}
      title="İlişkili parametre, modül, çıktı, gereksinim ve gate'ler"
      className={cn(
        'inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs text-fg-3 hover:bg-panel-2 hover:text-accent',
        className,
      )}
    >
      <BookOpen className="size-3.5" />
      {label}
    </button>
  );
}

/** Düğümün projedeki güncel durumu: değer, durum, kilit. */
function LiveLine({ n }: { n: XrefNode }) {
  const st = useStore();
  if (n.kind === 'param') {
    const p = st.params.find((r) => r.id === n.key);
    if (!p) return null;
    if (p.missing) return <Badge tone="ne">Girilmedi</Badge>;
    return (
      <span className="num text-sm">
        {fmtValue(p.display_value ?? p.si_value)} {p.unit_label}
        {p.source === 'placeholder' && (
          <Badge tone="fail" className="ml-2">
            yer tutucu
          </Badge>
        )}
      </span>
    );
  }
  if (n.kind === 'output') {
    const m = st.evaluation?.analysis.modules.find((r) => r.module_id === n.q.module);
    const o = m?.outputs.find((r) => r.id === n.key);
    if (!o) return <span className="text-xs text-fg-3">Bu analizde hesaplanmadı</span>;
    return (
      <span className="num text-sm">
        {fmtValue(o.display_value)} {o.unit_label}
      </span>
    );
  }
  if (n.kind === 'module') {
    const m = st.evaluation?.analysis.modules.find((r) => r.module_id === n.key);
    return m ? <Badge tone={m.status === 'success' ? 'pass' : m.status === 'warning' ? 'warn' : 'fail'}>{m.status}</Badge> : null;
  }
  if (n.kind === 'req') {
    const r = st.evaluation?.requirements.results.find((x) => x.id === n.key);
    if (!r) return null;
    return (
      <span className="flex items-center gap-2 text-sm">
        <Badge tone={STATUS[r.status].tone}>{STATUS[r.status].label}</Badge>
        {r.display_value !== null && (
          <span className="num">
            {fmtValue(r.display_value)} {r.unit_label}
          </span>
        )}
      </span>
    );
  }
  if (n.kind === 'gate' && st.gates) {
    const locked = st.gates.locked.includes(n.key);
    return <Badge tone={locked ? 'pass' : 'muted'}>{locked ? 'Kilitli' : 'Açık'}</Badge>;
  }
  return null;
}

function Chip({ id, onPick }: { id: string; onPick: (id: string) => void }) {
  const { index } = useXref();
  const n = index?.nodes[id];
  if (!n) return null;
  return (
    <button
      type="button"
      onClick={() => onPick(id)}
      title={n.sub}
      className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-left text-sm hover:bg-panel-2"
    >
      <span className={cn('size-1.5 shrink-0 rounded-full', DOT[KIND_TONE[n.kind]] ?? 'bg-accent')} />
      <span className="min-w-0 flex-1 truncate">{n.title}</span>
      <span className="shrink-0 font-mono text-[11px] text-fg-3">{n.kind === 'output' || n.kind === 'param' ? n.key : ''}</span>
    </button>
  );
}

function Group({ label, ids, onPick }: { label: string; ids: string[]; onPick: (id: string) => void }) {
  const [all, setAll] = useState(false);
  const shown = all ? ids : ids.slice(0, GROUP_LIMIT);
  return (
    <section>
      <h3 className="mb-1 px-2 text-[11px] font-semibold tracking-wide text-fg-3 uppercase">
        {label} <span className="num font-normal">({ids.length})</span>
      </h3>
      <div>
        {shown.map((id) => (
          <Chip key={id} id={id} onPick={onPick} />
        ))}
      </div>
      {ids.length > GROUP_LIMIT && (
        <button type="button" className="px-2 text-xs text-accent hover:underline" onClick={() => setAll(!all)}>
          {all ? 'Daha az' : `Tümü (${ids.length})`}
        </button>
      )}
    </section>
  );
}

function BknzPanel({ id, canBack, onBack, onClose }: { id: string; canBack: boolean; onBack: () => void; onClose: () => void }) {
  const x = useXref();
  const n = x.index?.nodes[id];
  useEffect(() => {
    const f = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', f);
    return () => window.removeEventListener('keydown', f);
  }, [onClose]);
  return (
    <aside
      role="dialog"
      aria-label="Bknz"
      className="fixed inset-y-0 right-0 z-40 flex w-full max-w-md flex-col border-l border-line bg-panel shadow-xl"
    >
      <div className="flex items-center gap-1 border-b border-line px-3 py-2">
        <Button size="sm" variant="ghost" onClick={onBack} disabled={!canBack} aria-label="Geri">
          <ArrowLeft className="size-4" />
        </Button>
        <div className="flex flex-1 items-center gap-1.5 text-sm font-semibold">
          <BookOpen className="size-4 text-fg-3" /> Bknz.
        </div>
        <Button size="sm" variant="ghost" onClick={x.openSearch} aria-label="Ara">
          <Search className="size-4" />
        </Button>
        <Button size="sm" variant="ghost" onClick={onClose} aria-label="Kapat">
          <X className="size-4" />
        </Button>
      </div>
      {!n ? (
        <div className="p-6 text-sm text-fg-3">{x.error ?? (x.index ? `Bulunamadı: ${id}` : 'Yükleniyor…')}</div>
      ) : (
        <div className="min-h-0 flex-1 space-y-4 overflow-auto p-4">
          <div className="space-y-1.5">
            <Badge tone={KIND_TONE[n.kind]}>{x.index!.kinds[n.kind]}</Badge>
            <h2 className="text-base leading-snug font-semibold">{n.title}</h2>
            <div className="font-mono text-xs text-fg-3">{n.key}</div>
            {n.sub && <p className="text-sm text-fg-2">{n.sub}</p>}
            {n.facts && <p className="text-xs text-fg-3">{n.facts.join(' · ')}</p>}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <LiveLine n={n} />
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  go(n.page as Page, n.q);
                  onClose();
                }}
              >
                Sayfasına git <ArrowRight className="size-3.5" />
              </Button>
            </div>
          </div>
          {n.rel.length === 0 && <p className="text-sm text-fg-3">İlişkili varlık yok.</p>}
          {n.rel.map((g) => (
            <Group key={`${id}:${g.label}`} label={g.label} ids={g.ids} onPick={x.open} />
          ))}
        </div>
      )}
    </aside>
  );
}

function SearchPalette({ onClose }: { onClose: () => void }) {
  const x = useXref();
  const [q, setQ] = useState('');
  const [kind, setKind] = useState<XrefKind | ''>('');
  const [sel, setSel] = useState(0);
  const hits = useMemo(() => (x.index ? searchXref(x.index, q, kind) : []), [x.index, q, kind]);
  useEffect(() => setSel(0), [q, kind]);
  const pick = (id: string, direct: boolean) => {
    const n = x.index?.nodes[id];
    if (direct && n) {
      go(n.page as Page, n.q);
      onClose();
    } else x.open(id);
  };
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/30 p-4 pt-[12vh]" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-label="Ara"
        className="w-full max-w-xl overflow-hidden rounded-xl border border-line bg-panel shadow-2xl"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 border-b border-line px-3">
          <Search className="size-4 text-fg-3" />
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose();
              else if (e.key === 'ArrowDown') (e.preventDefault(), setSel((s) => Math.min(s + 1, hits.length - 1)));
              else if (e.key === 'ArrowUp') (e.preventDefault(), setSel((s) => Math.max(s - 1, 0)));
              else if (e.key === 'Enter' && hits[sel]) pick(hits[sel][0], e.shiftKey);
            }}
            placeholder="Parametre, gereksinim, çıktı, modül, gate ara…"
            aria-label="Arama"
            className="h-11 flex-1 bg-transparent text-sm outline-none"
          />
          <kbd className="rounded border border-line px-1.5 text-[11px] text-fg-3">Esc</kbd>
        </div>
        <div className="flex flex-wrap gap-1 border-b border-line px-3 py-2" role="group" aria-label="Tür">
          {(['', ...KIND_ORDER] as (XrefKind | '')[]).map((k) => (
            <button
              key={k || 'all'}
              type="button"
              aria-pressed={kind === k}
              onClick={() => setKind(k)}
              className={cn(
                'rounded-md px-2 py-0.5 text-xs',
                kind === k ? 'bg-accent text-white' : 'text-fg-2 hover:bg-panel-2',
              )}
            >
              {k ? x.index?.kinds[k] : 'Tümü'}
            </button>
          ))}
        </div>
        <div className="max-h-[50vh] overflow-auto py-1">
          {!x.index && <div className="px-4 py-6 text-sm text-fg-3">{x.error ?? 'Dizin yükleniyor…'}</div>}
          {x.index && q && hits.length === 0 && <div className="px-4 py-6 text-sm text-fg-3">Sonuç yok.</div>}
          {x.index && !q && (
            <div className="px-4 py-4 text-xs text-fg-3">
              Yazmaya başla. Enter: Bknz panelinde aç (ilişkileriyle) · Shift+Enter: doğrudan sayfasına git.
            </div>
          )}
          {hits.map(([id, n], i) => (
            <button
              key={id}
              type="button"
              onMouseEnter={() => setSel(i)}
              onClick={(e) => pick(id, e.shiftKey)}
              className={cn('flex w-full items-center gap-3 px-3 py-1.5 text-left', i === sel && 'bg-panel-2')}
            >
              <Badge tone={KIND_TONE[n.kind]} className="w-20 shrink-0 justify-center">
                {x.index!.kinds[n.kind]}
              </Badge>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm">{n.title}</span>
                <span className="block truncate text-xs text-fg-3">{n.sub || n.key}</span>
              </span>
              <span className="hidden shrink-0 font-mono text-[11px] text-fg-3 sm:block">{n.key}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
