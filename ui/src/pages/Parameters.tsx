import { ChartNoAxesColumn, Lock, Pencil, RotateCcw, Search, Trash2, Undo2 } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';

import { Bknz } from '../components/Bknz';
import HardpointsCard from '../components/HardpointsCard';
import SweepDialog from '../components/SweepDialog';
import { Badge, Button, Card, cn, Dialog, Empty, Field, Input, Mono, Select } from '../components/ui';
import { CHOICE_LABEL, SOURCE, VALIDATION, fmtValue, nf } from '../lib/format';
import { go, type Route } from '../lib/router';
import { storage, useStore } from '../lib/store';
import type { Derived, ParamRow, Source } from '../lib/types';

const SOURCE_TONE: Record<Source, string> = {
  measured: 'pass',
  calculated: 'info',
  estimated: 'warn',
  design_target: 'accent',
  imported: 'muted',
  placeholder: 'fail',
};

export default function Parameters({ route }: { route: Route }) {
  const st = useStore();
  const focus = route.q.get('id');
  const [q, setQ] = useState('');
  const qGroup = route.q.get('group');
  const [group, setGroup] = useState<string>(qGroup === 'missing' ? MISSING : focus ? focus.split('.')[0] : '');
  useEffect(() => {
    if (qGroup === 'missing') setGroup(MISSING);
  }, [qGroup]);
  const [editing, setEditing] = useState<ParamRow | null>(null);
  const sweepId = route.q.get('sweep');
  const sweeping = sweepId ? st.params.find((p) => p.id === sweepId) ?? null : null;
  const [applyOpen, setApplyOpen] = useState(false);
  const live = st.backend?.mode === 'live';
  const inScenario = st.scenario !== 'base';
  const scName = st.scenarios.find((x) => x.id === st.scenario)?.name ?? st.scenario;
  const [onlyOver, setOnlyOver] = useState(false);

  useEffect(() => {
    if (focus) {
      setGroup(focus.split('.')[0]);
      requestAnimationFrame(() => document.getElementById(`p-${focus}`)?.scrollIntoView?.({ block: "center" }));
    }
  }, [focus]);

  const groups = useMemo(() => {
    const m = new Map<string, { name: string; n: number }>();
    for (const p of st.params) m.set(p.group, { name: p.group_name, n: (m.get(p.group)?.n ?? 0) + 1 });
    return [...m.entries()];
  }, [st.params]);
  const pend = new Map(st.pending.map((c) => [c.id, c]));
  const nMissing = st.params.filter((p) => p.missing).length;
  const rows = st.params.filter(
    (p) =>
      (!group || (group === MISSING ? p.missing : p.group === group)) &&
      (!onlyOver || p.overridden) &&
      (!q || `${p.name} ${p.id} ${p.description}`.toLocaleLowerCase('tr').includes(q.toLocaleLowerCase('tr'))),
  );

  return (
    <div className="grid gap-4 lg:grid-cols-[220px_1fr]">
      <Card className="h-fit">
        <div className="p-2">
          <GroupBtn active={!group} onClick={() => setGroup('')} name="Tümü" n={st.params.length} />
          {nMissing > 0 && (
            <GroupBtn active={group === MISSING} onClick={() => setGroup(MISSING)} name="Girilmemiş" n={nMissing} tone="warn" />
          )}
          {groups.map(([g, { name, n }]) => (
            <GroupBtn key={g} active={group === g} onClick={() => setGroup(g)} name={name} n={n} />
          ))}
        </div>
      </Card>

      <div className="min-w-0 space-y-4">
        <DerivedBanner />
        {st.pending.length > 0 && (
          <Card className="border-accent/40">
            <div className="flex flex-wrap items-center gap-3 px-4 py-3">
              <div className="flex-1 text-sm">
                <span className="font-medium">
                  {st.pending.length} bekleyen değişiklik{inScenario ? ` (${scName} senaryosu)` : ' (temel set)'}.
                </span>{' '}
                <span className="text-fg-2">Hepsi tek revizyon olarak, bir sebeple kaydedilir; ardından analiz yeniden çalışır.</span>
              </div>
              <Button size="sm" variant="ghost" onClick={st.clearPending}>
                <Undo2 className="size-3.5" /> Vazgeç
              </Button>
              <Button size="sm" variant="primary" onClick={() => setApplyOpen(true)}>
                Kaydet ve hesapla
              </Button>
            </div>
            <div className="divide-y divide-line border-t border-line">
              {st.pending.map((c) => (
                <div key={c.id} className="flex items-center gap-3 px-4 py-2 text-sm">
                  <span className="flex-1">{c.name}</span>
                  <span className="num text-fg-3">
                    {c.remove ? (
                      <b className="text-fg">temel değere dön</b>
                    ) : (
                      <>
                        {fmtValue(c.previous)} → <b className="text-fg">{fmtValue(c.value)}</b> {c.unit_label}
                      </>
                    )}
                  </span>
                  <Badge tone={SOURCE_TONE[c.source]}>{SOURCE[c.source]}</Badge>
                  <button onClick={() => st.unstage(c.id)} className="text-fg-3 hover:text-fail" aria-label="Kaldır">
                    <Trash2 className="size-4" />
                  </button>
                </div>
              ))}
            </div>
          </Card>
        )}
        {group === 'hardpoints' && <HardpointsCard onParameters />}

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative min-w-56 flex-1">
            <Search className="pointer-events-none absolute top-2.5 left-3 size-4 text-fg-3" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Parametre ara (ad, kimlik, açıklama)" className="pl-9" />
          </div>
          {inScenario && (
            <label className="flex items-center gap-2 text-sm text-fg-2">
              <input
                type="checkbox"
                checked={onlyOver}
                onChange={(e) => {
                  setOnlyOver(e.target.checked);
                  if (e.target.checked) setGroup('');
                }}
              />
              Yalnız senaryo farkları ({st.params.filter((p) => p.overridden).length})
            </label>
          )}
        </div>

        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-line bg-panel-2 text-xs text-fg-3">
                <tr>
                  <th className="px-4 py-2 text-left font-medium">Parametre</th>
                  <th className="px-4 py-2 text-right font-medium">Değer</th>
                  <th className="px-2 py-2 text-left font-medium">Birim</th>
                  <th className="px-4 py-2 text-left font-medium">Kaynak</th>
                  <th className="px-4 py-2 text-left font-medium">Doğrulama</th>
                  <th className="px-2 py-2 text-right font-medium">Rev.</th>
                  <th className="w-10" />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((p) => {
                  const c = pend.get(p.id);
                  return (
                    <tr key={p.id} id={`p-${p.id}`} className={cn('align-top hover:bg-panel-2/60', p.id === focus && 'bg-accent-soft/50')}>
                      <td className="px-4 py-2">
                        <div title={p.description} className="flex items-center gap-1.5">
                          {p.gate_locked && (
                            <Lock className="size-3 shrink-0 text-fg-3" aria-label={`${p.gate} kilitli`} />
                          )}
                          {p.name}
                          {p.gate && <span className="font-mono text-[10px] text-fg-3">{p.gate}</span>}
                        </div>
                        <div className="flex items-center gap-1">
                          <Mono>{p.id}</Mono>
                          <Bknz id={`param:${p.id}`} className="-my-0.5" />
                        </div>
                        {p.note && <div className="mt-0.5 text-[11px] text-fg-3">{p.note}</div>}
                        {p.missing && (p.used_by?.length ?? 0) > 0 && (
                          <div className="mt-0.5 text-[11px] text-warn" title={p.used_by!.join(', ')}>
                            {p.used_by!.length} modül bu değeri bekliyor
                          </div>
                        )}
                        {p.overridden && (
                          <div className="mt-1 flex items-center gap-1.5">
                            <Badge tone="accent">Senaryo farkı</Badge>
                            <span className="num text-[11px] text-fg-3">
                              temel: {fmtValue(p.base_display_value ?? null)} {p.unit_label}
                            </span>
                          </div>
                        )}
                      </td>
                      <td className="num px-4 py-2 text-right whitespace-nowrap">
                        {c ? (
                          <>
                            <span className="text-fg-3 line-through">{fmtValue(p.display_value ?? p.si_value)}</span>{' '}
                            <b className="text-accent">{fmtValue(c.value)}</b>
                          </>
                        ) : p.missing ? (
                          <span className="text-fg-3">—</span>
                        ) : (
                          fmtValue(p.display_value ?? p.si_value)
                        )}
                      </td>
                      <td className="px-2 py-2 text-fg-3">{p.unit_label}</td>
                      <td className="px-4 py-2">
                        {p.source ? (
                          <Badge tone={SOURCE_TONE[p.source]}>{SOURCE[p.source]}</Badge>
                        ) : (
                          <Badge tone="warn">Girilmedi</Badge>
                        )}
                      </td>
                      <td className="px-4 py-2">
                        {p.validation && (
                          <Badge tone={p.validation === 'unverified' ? 'muted' : 'pass'}>{VALIDATION[p.validation]}</Badge>
                        )}
                      </td>
                      <td className="num px-2 py-2 text-right text-fg-3">{p.revision ?? ''}</td>
                      <td className="px-2 py-1.5 whitespace-nowrap">
                        {p.overridden && (
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={!live}
                            aria-label={`${p.name} temele dön`}
                            title="Senaryo farkını kaldır (temel değere dön)"
                            onClick={() =>
                              st.stage({
                                id: p.id,
                                name: p.name,
                                value: NaN,
                                unit: p.display_unit ?? p.si_unit,
                                unit_label: p.unit_label ?? '',
                                source: p.source ?? 'estimated',
                                note: '',
                                previous: Array.isArray(p.display_value) || typeof p.display_value === 'number' ? p.display_value : null,
                                remove: true,
                              })
                            }
                          >
                            <RotateCcw className="size-3.5" />
                          </Button>
                        )}
                        {(p.kind === 'scalar' || p.kind === 'vector3') && !p.missing && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => go('parameters', { id: p.id, sweep: p.id })}
                            aria-label={`${p.name} etki analizi`}
                            title="Etki analizi: bu parametre değişince hangi gereksinim nasıl değişir"
                          >
                            <ChartNoAxesColumn className="size-3.5" />
                          </Button>
                        )}
                        {(p.kind === 'scalar' || p.kind === 'vector3' || p.kind === 'choice') && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setEditing(p)}
                            disabled={!live}
                            title={live ? 'Değiştir' : 'Önizlemede değiştirilemez'}
                            aria-label={`${p.name} değiştir`}
                          >
                            <Pencil className="size-3.5" />
                          </Button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {rows.length === 0 && <Empty>Aramaya uyan parametre yok.</Empty>}
          </div>
        </Card>
      </div>

      {editing && <EditDialog p={editing} onClose={() => setEditing(null)} />}
      {sweeping && <SweepDialog p={sweeping} onClose={() => go('parameters', { id: sweeping.id })} />}
      <ApplyDialog open={applyOpen} onClose={() => setApplyOpen(false)} />
    </div>
  );
}

const MISSING = '__missing';

function GroupBtn({
  active,
  onClick,
  name,
  n,
  tone,
}: {
  active: boolean;
  onClick: () => void;
  name: string;
  n: number;
  tone?: 'warn';
}) {
  return (
    <button
      onClick={onClick}
      className={cn(
        'flex w-full items-center justify-between rounded-lg px-3 py-1.5 text-sm text-fg-2 hover:bg-panel-2',
        active && 'bg-accent-soft font-medium text-accent hover:bg-accent-soft',
      )}
    >
      <span className={cn(tone === 'warn' && !active && 'text-warn')}>{name}</span>
      <span className={cn('num text-xs text-fg-3', tone === 'warn' && 'text-warn')}>{n}</span>
    </button>
  );
}

export function EditDialog({ p, onClose }: { p: ParamRow; onClose: () => void }) {
  if (p.kind === 'choice') return <ChoiceDialog p={p} onClose={onClose} />;
  return <NumberDialog p={p} onClose={onClose} />;
}

/** Seçenekli parametre (ör. pushrod bağlantısı, K-022): değer listeden seçilir. */
function ChoiceDialog({ p, onClose }: { p: ParamRow; onClose: () => void }) {
  const st = useStore();
  const cur = typeof p.si_value === 'string' ? p.si_value : null;
  const staged = st.pending.find((c) => c.id === p.id);
  const [val, setVal] = useState<string>(typeof staged?.value === 'string' ? staged.value : (cur ?? ''));
  const [source, setSource] = useState<Source>(staged?.source ?? (p.source && p.source !== 'imported' ? p.source : 'design_target'));
  const [note, setNote] = useState(staged?.note ?? '');
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={p.name}
      description={p.description || undefined}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            İptal
          </Button>
          <Button
            variant="primary"
            disabled={!val || val === cur}
            onClick={() => {
              st.stage({ id: p.id, name: p.name, value: val, unit: '', unit_label: '', source, note, previous: cur });
              onClose();
            }}
          >
            Bekleyenlere ekle
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Mono>{p.id}</Mono>
        {p.gate_locked && (
          <div className="rounded-lg bg-warn/10 px-3 py-2 text-xs text-warn">
            {p.gate} kilitli. Bu değer bekleyenlere eklenebilir; kaydederken kilit açma onayı istenir.
          </div>
        )}
        <Field label="Değer">
          <Select value={val} onChange={(e) => setVal(e.target.value)} className="w-full" aria-label="Değer">
            <option value="" disabled>
              Seç…
            </option>
            {(p.choices ?? []).map((c) => (
              <option key={c} value={c}>
                {CHOICE_LABEL[c] ?? c}
              </option>
            ))}
          </Select>
        </Field>
        <div className="text-xs text-fg-3">{cur ? `Şu an: ${fmtValue(cur)}.` : 'Henüz girilmedi.'}</div>
        <Field label="Veri kaynağı">
          <Select value={source} onChange={(e) => setSource(e.target.value as Source)} className="w-full">
            {Object.entries(SOURCE).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Kaynak notu">
          <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="ör. CAD montajı, 2026-12-23" />
        </Field>
      </div>
    </Dialog>
  );
}

function NumberDialog({ p, onClose }: { p: ParamRow; onClose: () => void }) {
  const st = useStore();
  const isVec = p.kind === 'vector3';
  const cur: number[] = Array.isArray(p.display_value)
    ? p.display_value
    : typeof p.display_value === 'number'
      ? [p.display_value]
      : [];
  const staged = st.pending.find((c) => c.id === p.id);
  const start = staged && typeof staged.value !== 'string' ? ([] as number[]).concat(staged.value) : cur;
  const nIn = isVec ? 3 : 1;
  // Girilmemiş parametrede kutular boş başlar (start boş dizi).
  const [vals, setVals] = useState<string[]>(
    Array.from({ length: nIn }, (_, i) => (start[i] !== undefined ? String(start[i]).replace('.', ',') : '')),
  );
  // İçe aktarılmış bir değeri değiştiren kişi artık onu içe aktarmıyor: kaynak bilinçli seçilsin diye öneri değişir.
  const [source, setSource] = useState<Source>(
    staged?.source ??
      (p.source === 'imported' || p.source === null
        ? p.group === 'targets' || p.group === 'hardpoints'
          ? 'design_target'
          : 'estimated'
        : p.source === 'placeholder'
          ? 'design_target' // yer tutucunun yerine gelen değer çoğunlukla CAD tasarım değeridir; kişi değiştirebilir
          : p.source),
  );
  const [note, setNote] = useState(staged?.note ?? '');
  const nums = vals.map((v) => Number(v.replace(',', '.')));
  const outs = nums.map(
    (n, i) =>
      vals[i].trim() !== '' &&
      Number.isFinite(n) &&
      ((p.display_min != null && n < p.display_min) || (p.display_max != null && n > p.display_max)),
  );
  const changed = nums.some((n, i) => n !== cur[i]);
  const ok = vals.every((v) => v.trim() !== '') && nums.every(Number.isFinite) && !outs.some(Boolean) && changed;
  const labels = isVec ? ['x (ileri)', 'y (sola)', 'z (yukarı)'] : ['Değer'];
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={p.name}
      description={p.description || undefined}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            İptal
          </Button>
          <Button
            variant="primary"
            disabled={!ok}
            onClick={() => {
              st.stage({
                id: p.id,
                name: p.name,
                value: isVec ? nums : nums[0],
                unit: p.display_unit ?? p.si_unit,
                unit_label: p.unit_label ?? '',
                source,
                note,
                previous: isVec ? cur : (cur[0] ?? null),
              });
              onClose();
            }}
          >
            Bekleyenlere ekle
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Mono>{p.id}</Mono>
        {p.gate_locked && (
          <div className="rounded-lg bg-warn/10 px-3 py-2 text-xs text-warn">
            {p.gate} kilitli. Bu değer bekleyenlere eklenebilir; kaydederken kilit açma onayı istenir.
          </div>
        )}
        {st.scenario !== 'base' && (
          <div className="rounded-lg bg-accent-soft px-3 py-2 text-xs text-accent">
            Bu değişiklik yalnız "{st.scenarios.find((x) => x.id === st.scenario)?.name}" senaryosuna yazılır; temel set
            değişmez.
          </div>
        )}
        <div className={cn('grid gap-3', isVec && 'grid-cols-3')}>
          {labels.map((l, i) => (
            <Field key={l} label={`${l} (${p.unit_label || 'birimsiz'})`}>
              <Input
                autoFocus={i === 0}
                inputMode="decimal"
                value={vals[i] ?? ''}
                onChange={(e) => setVals((v) => v.map((x, j) => (j === i ? e.target.value : x)))}
                className={cn('num', outs[i] && 'border-fail')}
                aria-label={l}
              />
            </Field>
          ))}
        </div>
        <div className="text-xs text-fg-3">
          {p.missing ? 'Henüz girilmedi.' : `Şu an ${fmtValue(p.display_value)} ${p.unit_label ?? ''}.`} Kabul aralığı {nf(p.display_min)} … {nf(p.display_max)}
          {isVec && ' (her bileşen)'}.{outs.some(Boolean) && <span className="ml-1 text-fail">Aralık dışında.</span>}
        </div>
        <Field label="Veri kaynağı" hint="Tahmini değeri ölçülmüş gibi işaretleme: bütün sonuçların güvenilirliği buna dayanır.">
          <Select value={source} onChange={(e) => setSource(e.target.value as Source)} className="w-full">
            {Object.entries(SOURCE).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Kaynak notu" hint="Ölçüm yöntemi, belge, hesap dosyası…">
          <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="ör. 2026-12-23 köşe tartımı" />
        </Field>
      </div>
    </Dialog>
  );
}

function ApplyDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const st = useStore();
  const [reason, setReason] = useState('');
  const [author, setAuthor] = useState(storage.get('vep.author') ?? '');
  const [unlock, setUnlock] = useState(false);
  const lk = lockedImpact(st);
  const ok = reason.trim().length >= 3 && author.trim().length > 0 && (lk.touched.length === 0 || unlock);
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      title="Değişiklikleri kaydet"
      description={`${st.pending.length} parametre ${st.scenario === 'base' ? 'temel sete' : `"${st.scenarios.find((x) => x.id === st.scenario)?.name}" senaryosuna`} tek revizyon olarak kaydedilecek ve analiz yeniden çalışacak.`}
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
              await st.apply(reason.trim(), author.trim(), lk.touched.length > 0 && unlock);
              setReason('');
              setUnlock(false);
              onClose();
            }}
          >
            Kaydet ve hesapla
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Değişikliğin sebebi" hint="Zorunlu. Revizyon geçmişinde ve raporlarda görünür.">
          <Input autoFocus value={reason} onChange={(e) => setReason(e.target.value)} placeholder="ör. Ön LLTD'yi frenle giriş dengesi için artır" />
        </Field>
        <Field label="Yapan">
          <Input value={author} onChange={(e) => setAuthor(e.target.value)} />
        </Field>
        {lk.touched.length > 0 && (
          <LockConsent touched={lk.touched} cascade={lk.cascade} checked={unlock} onChange={setUnlock} />
        )}
      </div>
    </Dialog>
  );
}

/** Bekleyen değişikliklerin dokunduğu kilitli gate'ler ve kilit açılınca onlarla açılacaklar. */
function lockedImpact(st: ReturnType<typeof useStore>) {
  const byId = new Map(st.params.map((p) => [p.id, p]));
  const touched = [
    ...new Set(st.pending.map((c) => byId.get(c.id)).filter((p) => p?.gate_locked && p.gate).map((p) => p!.gate!)),
  ];
  const order = (st.gates?.gates ?? []).map((g) => g.id);
  const cascade = [
    ...new Set(touched.flatMap((g) => st.gates?.gates.find((x) => x.id === g)?.cascade ?? [])),
  ].filter((g) => !touched.includes(g));
  const sort = (a: string[]) => [...a].sort((x, y) => order.indexOf(x) - order.indexOf(y));
  return { touched: sort(touched), cascade: sort(cascade) };
}

export function LockConsent({
  touched,
  cascade,
  checked,
  onChange,
}: {
  touched: string[];
  cascade: string[];
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <div className="space-y-2 rounded-lg border border-warn/50 bg-warn/5 px-3 py-2.5 text-sm">
      <div>
        <b>Kilitli gate'e dokunuyor: {touched.join(', ')}.</b> Kaydedince bu gate'lerin kilidi açılır
        {cascade.length > 0 && (
          <>
            ; onlara bağlı <b>{cascade.join(', ')}</b> da açılır
          </>
        )}
        . Açılan gate'ler Gate akışında yeniden onay (kilit) ister.
      </div>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
        Kilitleri açarak kaydet
      </label>
    </div>
  );
}


/** Sert noktalardan hesaplanan değerler girilen tasarım değerlerinden farklıysa güncelleme önerisi (K-015). */
function DerivedBanner() {
  const st = useStore();
  const [d, setD] = useState<Derived | null>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!st.backend) return;
    let live = true;
    st.backend
      .derived(st.units, st.scenario)
      .then((x) => live && setD(x))
      .catch(() => live && setD(null));
    return () => {
      live = false;
    };
  }, [st.backend, st.units, st.scenario, st.evaluation]);
  if (!d || !d.available) return null;
  const diff = d.rows.filter((r) => r.differs);
  if (diff.length === 0) return null;
  // Yer tutucu sert noktalardan hesaplanan değer "hesaplanmış" diye kaydedilmez: yer tutucu gerçek veriye dönüşmesin.
  const real = diff.filter((r) => !r.provisional?.length);
  const live = st.backend?.mode === 'live';
  return (
    <Card className="border-info/40">
      <div className="flex flex-wrap items-center gap-3 px-4 py-3">
        <div className="flex-1 text-sm">
          <span className="font-medium">Sert noktalardan hesaplanan {diff.length} değer girilenden farklı.</span>{' '}
          <span className="text-fg-2">
            KPI, kaster, roll center gibi değerler hâlâ elle girilenle hesaplanıyor; istersen hesaplananı kaydet.
            {real.length < diff.length &&
              ` ${diff.length - real.length} değer yer tutucu sert noktalardan geliyor, kaydedilmez.`}
          </span>
        </div>
        <Button size="sm" variant="ghost" onClick={() => setOpen(!open)}>
          {open ? 'Gizle' : 'Göster'}
        </Button>
        <Button
          size="sm"
          variant="primary"
          disabled={!live || real.length === 0}
          title={live ? '' : 'Önizlemede değiştirilemez'}
          onClick={() =>
            real.forEach((r) =>
              st.stage({
                id: r.param_id,
                name: r.name,
                value: Number(r.computed.toPrecision(6)),
                unit: r.unit,
                unit_label: r.unit_label,
                source: 'calculated',
                note: `${r.from_output} ${r.module_version ?? d.module_version ?? ''}, analiz ${d.analysis_id?.slice(0, 8) ?? ''}`,
                previous: r.current,
              }),
            )
          }
        >
          Hepsini bekleyenlere ekle
        </Button>
      </div>
      {open && (
        <table className="w-full border-t border-line text-sm">
          <tbody className="divide-y divide-line">
            {diff.map((r) => (
              <tr key={r.param_id}>
                <td className="px-4 py-1.5">
                  {r.name}
                  {r.provisional?.length ? (
                    <Badge tone="fail" className="ml-2">
                      Geçici
                    </Badge>
                  ) : null}
                  <div>
                    <Mono>{r.from_output}</Mono>
                  </div>
                </td>
                <td className="num px-3 py-1.5 text-right text-fg-3">{nf(r.current)}</td>
                <td className="px-1 text-fg-3">→</td>
                <td className="num px-3 py-1.5 font-medium">
                  {nf(r.computed)} <span className="font-normal text-fg-3">{r.unit_label}</span>
                </td>
                <td className="num px-4 py-1.5 text-right text-xs text-fg-3">
                  Δ {r.delta !== null && r.delta > 0 ? '+' : ''}
                  {nf(r.delta, 3)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}
