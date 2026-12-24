import { ArrowRight, CircleDashed, CircleDot, Lock, LockOpen, Pencil, TriangleAlert } from 'lucide-react';
import { useState } from 'react';

import { Bknz } from '../components/Bknz';
import HardpointsCard from '../components/HardpointsCard';
import { Badge, Button, Card, CardHeader, cn, Dialog, Empty, Field, Input, Mono, StatusBadge } from '../components/ui';
import { fmtValue, STATUS_ORDER } from '../lib/format';
import { go, type Route } from '../lib/router';
import { storage, useStore } from '../lib/store';
import type { GateRow, ParamRow } from '../lib/types';
import { EditDialog } from './Parameters';

/** Bir gate'in durumu: kilitli, kilitlenebilir, engelli (gereksinim), kullanılamaz (ön koşul). */
function state(g: GateRow): { label: string; tone: string } {
  if (g.locked) return g.stale ? { label: 'Kilitli · kural karşılanmıyor', tone: 'warn' } : { label: 'Kilitli', tone: 'pass' };
  if (!g.available) return { label: 'Ön koşul bekliyor', tone: 'muted' };
  return g.can_lock ? { label: 'Kilitlenebilir', tone: 'accent' } : { label: 'Engelli', tone: 'fail' };
}

function GateIcon({ g }: { g: GateRow }) {
  if (g.locked) return <Lock className={cn('size-3.5', g.stale ? 'text-warn' : 'text-pass')} aria-label="kilitli" />;
  if (g.available) return <CircleDot className="size-3.5 text-accent" aria-label="açık" />;
  return <CircleDashed className="size-3.5 text-fg-3" aria-label="ön koşul bekliyor" />;
}

/** Sıradaki çalışılacak gate: kilitli olmayan ilk kullanılabilir gate. */
export function nextOpenGate(gates: GateRow[]): GateRow | undefined {
  return gates.find((g) => !g.locked && g.available);
}

export default function Gates({ route }: { route: Route }) {
  const st = useStore();
  const gv = st.gates;
  if (!gv) return <Empty>Gate verisi yok.</Empty>;
  const sel = gv.gates.find((g) => g.id === route.q.get('gate')) ?? nextOpenGate(gv.gates) ?? gv.gates[0];
  const nLocked = gv.locked.length;
  return (
    <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
      <Card className="h-fit">
        <div className="border-b border-line px-4 py-3 text-xs text-fg-2">
          <div className="mb-1.5 flex justify-between">
            <span>Onaylanan gate</span>
            <span className="num">
              {nLocked}/{gv.gates.length}
            </span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-panel-2">
            <div className="h-full rounded-full bg-pass" style={{ width: `${(100 * nLocked) / gv.gates.length}%` }} />
          </div>
        </div>
        <div className="space-y-3 p-2">
          {gv.departments.map((d) => (
            <div key={d.id}>
              <div className="px-2 pb-1 text-[11px] font-medium tracking-wide text-fg-3 uppercase">{d.name}</div>
              {gv.gates
                .filter((g) => g.dept === d.id)
                .map((g) => (
                  <button
                    key={g.id}
                    onClick={() => go('gates', { gate: g.id })}
                    className={cn(
                      'flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm text-fg-2 hover:bg-panel-2',
                      g.id === sel.id && 'bg-accent-soft font-medium text-accent hover:bg-accent-soft',
                      !g.available && !g.locked && 'opacity-60',
                    )}
                  >
                    <GateIcon g={g} />
                    <span className="w-6 font-mono text-xs">{g.id}</span>
                    <span className="flex-1 truncate">{g.name}</span>
                    {!g.locked && g.available && g.blockers.length > 0 && <Badge tone="fail">{g.blockers.length}</Badge>}
                    {!g.locked && g.available && !g.blockers.length && g.warnings > 0 && <Badge tone="warn">{g.warnings}</Badge>}
                  </button>
                ))}
            </div>
          ))}
        </div>
      </Card>
      <GateDetail key={sel.id} g={sel} all={gv.gates} />
    </div>
  );
}

function GateDetail({ g, all }: { g: GateRow; all: GateRow[] }) {
  const st = useStore();
  const live = st.backend?.mode === 'live';
  const [editing, setEditing] = useState<ParamRow | null>(null);
  const [dlg, setDlg] = useState<'lock' | 'unlock' | null>(null);
  const s = state(g);
  const byId = new Map(st.evaluation?.requirements.results.map((r) => [r.id, r]) ?? []);
  const reqs = g.requirements
    .map((id) => byId.get(id))
    .filter((r): r is NonNullable<typeof r> => !!r)
    .sort(
      (a, b) =>
        Number(!g.blockers.includes(a.id)) - Number(!g.blockers.includes(b.id)) ||
        STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status),
    );
  const pById = new Map(st.params.map((p) => [p.id, p]));
  const params = g.params.map((id) => pById.get(id)).filter((p): p is ParamRow => !!p);
  const pend = new Set(st.pending.map((c) => c.id));
  const gi = (id: string) => all.find((x) => x.id === id);
  // Gate VD gibi: önceki gate'ler kilitli değilse ya da gate kilitliyse değerler burada düzenlenmez
  const editable = live && g.available && !g.locked;
  const prereq = [...all.filter((x) => x.dept === g.dept && all.indexOf(x) < all.indexOf(g)).map((x) => x.id), ...g.req];

  return (
    <div className="min-w-0 space-y-4">
      <Card>
        <div className="space-y-3 px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-semibold">{g.id}</span>
            <h2 className="text-lg font-semibold">{g.full}</h2>
            <Badge tone={s.tone}>{s.label}</Badge>
            <Bknz id={`gate:${g.id}`} className="ml-auto" />
          </div>
          <p className="text-sm leading-relaxed text-fg-2">{g.why}</p>
          {prereq.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-xs text-fg-3">
              Ön koşul:
              {prereq.map((id) => (
                <button key={id} onClick={() => go('gates', { gate: id })}>
                  <Badge tone={gi(id)?.locked ? 'pass' : 'muted'}>
                    {gi(id)?.locked ? <Lock className="size-2.5" /> : null}
                    {id}
                  </Badge>
                </button>
              ))}
            </div>
          )}
          {g.locked && g.stale && (
            <div className="flex gap-2 rounded-lg bg-warn/10 px-3 py-2 text-sm text-warn">
              <TriangleAlert className="mt-0.5 size-4 shrink-0" />
              <span>
                Kilitli, ama şu an {g.blockers.length} gereksinim karşılanmıyor ya da değerlendirilemiyor. Onay ya
                içe aktarmadan geldi ya da sonradan bir değer değişti; kilidi açıp yeniden değerlendir.
              </span>
            </div>
          )}
        </div>
        <LockBar g={g} all={all} live={live} onLock={() => setDlg('lock')} onUnlock={() => setDlg('unlock')} />
      </Card>

      {g.id === 'V9' && <HardpointsCard />}

      <Card>
        <CardHeader
          title="Gereksinimler"
          sub={`${reqs.length} gereksinim · ${g.counts.pass} geçti, ${g.warnings} uyarı, ${g.counts.fail} kaldı, ${g.counts.not_evaluated} değerlendirilemedi`}
        />
        {reqs.length === 0 ? (
          <Empty>Bu gate'e bağlı gereksinim yok.</Empty>
        ) : (
          <div className="divide-y divide-line">
            {reqs.map((r) => (
              <button
                key={r.id}
                onClick={() => go('requirements', { id: r.id })}
                className="flex w-full items-start gap-3 px-4 py-2.5 text-left hover:bg-panel-2"
              >
                <div className="w-32 shrink-0">
                  <StatusBadge status={r.status} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-sm">{r.title}</div>
                  <div className="mt-0.5 line-clamp-2 text-xs text-fg-3">{r.message}</div>
                </div>
                {r.provisional?.length ? <Badge tone="fail">Geçici</Badge> : null}
              </button>
            ))}
          </div>
        )}
      </Card>

      <Card>
        <CardHeader
          title="Kararlar (parametreler)"
          sub={
            g.locked
              ? 'Kilitli: değiştirmek için kilidi aç.'
              : !g.available
                ? 'Ön koşul gate\'leri kilitlenince düzenlenir.'
                : `${g.missing_params.length ? `${g.missing_params.length} parametre girilmedi. ` : ''}Değişiklikler bekleyenlere eklenir, Parametreler sayfasından tek revizyonla kaydedilir.`
          }
          right={
            st.pending.length > 0 ? (
              <Button size="sm" variant="primary" onClick={() => go('parameters')}>
                {st.pending.length} bekleyeni kaydet <ArrowRight className="size-3.5" />
              </Button>
            ) : undefined
          }
        />
        {params.length === 0 ? (
          <Empty>Bu gate'in parametresi yok.</Empty>
        ) : (
          <table className="w-full text-sm">
            <tbody className="divide-y divide-line">
              {params.map((p) => (
                <tr key={p.id} className={cn(pend.has(p.id) && 'bg-accent-soft/40')}>
                  <td className="px-4 py-2">
                    <div>{p.name}</div>
                    <Mono>{p.id}</Mono>
                  </td>
                  <td className="num px-3 py-2 text-right whitespace-nowrap">
                    {p.missing ? <Badge tone="warn">Girilmedi</Badge> : fmtValue(p.display_value ?? p.si_value)}
                  </td>
                  <td className="px-2 py-2 text-fg-3">{p.unit_label}</td>
                  <td className="w-10 px-2 py-1.5">
                    {(p.kind === 'scalar' || p.kind === 'vector3') && (
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={!editable}
                        onClick={() => setEditing(p)}
                        aria-label={`${p.name} değiştir`}
                        title={editable ? 'Değiştir' : g.locked ? 'Kilitli' : 'Ön koşul bekliyor'}
                      >
                        <Pencil className="size-3.5" />
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      {editing && <EditDialog p={editing} onClose={() => setEditing(null)} />}
      {dlg === 'lock' && <LockDialog g={g} all={all} onClose={() => setDlg(null)} />}
      {dlg === 'unlock' && <UnlockDialog g={g} onClose={() => setDlg(null)} />}
    </div>
  );
}

function LockBar({
  g,
  all,
  live,
  onLock,
  onUnlock,
}: {
  g: GateRow;
  all: GateRow[];
  live: boolean;
  onLock: () => void;
  onUnlock: () => void;
}) {
  let msg: string;
  let action = null;
  if (g.locked) {
    msg = g.cascade.length
      ? `Kilitli. Açarsan ${g.cascade.length} bağlı gate de açılır (${g.cascade.join(', ')}).`
      : 'Kilitli. Ona bağlı kilitli gate yok.';
    action = (
      <Button size="sm" variant="outline" onClick={onUnlock} disabled={!live}>
        <LockOpen className="size-3.5" /> Kilidi aç
      </Button>
    );
  } else if (!g.available) {
    msg = g.blocked_reason ?? 'Ön koşul bekliyor.';
  } else if (!g.can_lock) {
    msg = `Kilitlenemez: ${g.blocked_reason}. Engel kalkmadan onay verilmez.`;
  } else {
    msg = g.warnings ? `${g.warnings} uyarı var; kabul ediyorsan kilitleyebilirsin.` : 'Bütün gereksinimler geçiyor.';
    action = (
      <Button size="sm" variant="primary" onClick={onLock} disabled={!live}>
        <Lock className="size-3.5" /> Kilitle
      </Button>
    );
  }
  const next = all.find((x) => x.dept === g.dept && all.indexOf(x) > all.indexOf(g));
  return (
    <div className="flex flex-wrap items-center gap-3 border-t border-line bg-panel-2/60 px-5 py-3 text-sm">
      <span className={cn('flex-1', !g.locked && g.available && !g.can_lock && 'text-fail')}>{msg}</span>
      {!live && <span className="text-xs text-fg-3">Önizlemede kilitlenemez</span>}
      {action}
      {g.locked && next && (
        <Button size="sm" variant="ghost" onClick={() => go('gates', { gate: next.id })}>
          {next.id} {next.name} <ArrowRight className="size-3.5" />
        </Button>
      )}
    </div>
  );
}

function LockDialog({ g, all, onClose }: { g: GateRow; all: GateRow[]; onClose: () => void }) {
  const st = useStore();
  const [note, setNote] = useState('');
  const [author, setAuthor] = useState(storage.get('vep.author') ?? '');
  const warns = (st.evaluation?.requirements.results ?? []).filter((r) => g.requirements.includes(r.id) && r.status === 'warn');
  const ok = author.trim().length > 0;
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={`${g.id} ${g.name}: kilitle`}
      description="Kilit bir tasarım onayıdır. Bu gate'in değerleri ancak kilit açılarak değişir; sonraki gate'ler bu değerlere dayanır."
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            İptal
          </Button>
          <Button
            variant="primary"
            disabled={!ok || !!st.busy}
            onClick={async () => {
              storage.set('vep.author', author.trim());
              if (await st.lockGate(g.id, author.trim(), note.trim())) {
                onClose();
                // Gate VD gibi: sıradaki açık gate'e geç
                const after = all.filter((x) => all.indexOf(x) > all.indexOf(g));
                const nx = after.find((x) => x.dept === g.dept) ?? all.find((x) => !x.locked && x.id !== g.id);
                if (nx) go('gates', { gate: nx.id });
              }
            }}
          >
            Kilitle
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        {warns.length > 0 && (
          <div className="rounded-lg bg-warn/10 px-3 py-2 text-sm">
            <div className="mb-1 font-medium text-warn">{warns.length} uyarı kabul edilecek (revizyona yazılır):</div>
            <ul className="list-disc space-y-0.5 pl-5 text-xs text-fg-2">
              {warns.map((w) => (
                <li key={w.id}>
                  {w.title}: {w.message}
                </li>
              ))}
            </ul>
          </div>
        )}
        <Field label="Not (isteğe bağlı)" hint="Ör. uyarıyı neden kabul ettiğin.">
          <Input value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        <Field label="Yapan">
          <Input value={author} onChange={(e) => setAuthor(e.target.value)} />
        </Field>
      </div>
    </Dialog>
  );
}

function UnlockDialog({ g, onClose }: { g: GateRow; onClose: () => void }) {
  const st = useStore();
  const [reason, setReason] = useState('');
  const [author, setAuthor] = useState(storage.get('vep.author') ?? '');
  const ok = reason.trim().length >= 3 && author.trim().length > 0;
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={`${g.id} ${g.name}: kilidi aç`}
      description={
        g.cascade.length
          ? `Bağlı ${g.cascade.length} gate de açılır: ${g.cascade.join(', ')}. Hepsi yeniden onay ister.`
          : 'Bu gate\'e bağlı kilitli gate yok.'
      }
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            İptal
          </Button>
          <Button
            variant="primary"
            disabled={!ok || !!st.busy}
            onClick={async () => {
              storage.set('vep.author', author.trim());
              if (await st.unlockGate(g.id, author.trim(), reason.trim())) onClose();
            }}
          >
            Kilidi aç
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Field label="Sebep" hint="Zorunlu. Revizyon geçmişine yazılır.">
          <Input autoFocus value={reason} onChange={(e) => setReason(e.target.value)} placeholder="ör. Kol boyu yeniden seçilecek" />
        </Field>
        <Field label="Yapan">
          <Input value={author} onChange={(e) => setAuthor(e.target.value)} />
        </Field>
      </div>
    </Dialog>
  );
}
