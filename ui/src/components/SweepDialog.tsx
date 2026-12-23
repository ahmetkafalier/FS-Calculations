import { Loader2 } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { nf, STATUS } from '../lib/format';
import { go } from '../lib/router';
import { useStore } from '../lib/store';
import type { ParamRow, Sweep } from '../lib/types';
import { Button, cn, Dialog, Field, Input, Segmented } from './ui';

const CELL: Record<string, string> = {
  pass: 'bg-pass/70',
  warn: 'bg-warn/75',
  fail: 'bg-fail/80',
  info: 'bg-info/60',
  ne: 'bg-ne/70',
  muted: 'bg-muted/40',
};

const num = (s: string) => (s.trim() === '' ? undefined : Number(s.replace(',', '.')));

/** Bir parametrenin taranması: her gereksinimin durumu değer boyunca, uygun aralıklar. */
export default function SweepDialog({ p, onClose }: { p: ParamRow; onClose: () => void }) {
  const st = useStore();
  const [data, setData] = useState<Sweep | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [lo, setLo] = useState('');
  const [hi, setHi] = useState('');
  const [onlyVar, setOnlyVar] = useState(true);
  const isVec = p.kind === 'vector3';
  const [comp, setComp] = useState<'x' | 'y' | 'z'>('z');
  const target = isVec ? `${p.id}[${comp}]` : p.id;

  const run = useCallback(
    async (range?: { lo?: number; hi?: number }) => {
      if (!st.backend) return;
      setLoading(true);
      setErr(null);
      try {
        const w = await st.backend.sweep(st.units, st.scenario, target, range);
        setData(w);
        setLo(String(Number(w.xs[0].toPrecision(4))).replace('.', ','));
        setHi(String(Number(w.xs[w.xs.length - 1].toPrecision(4))).replace('.', ','));
      } catch (e) {
        setErr((e as Error).message);
      } finally {
        setLoading(false);
      }
    },
    [st.backend, st.units, st.scenario, target],
  );
  useEffect(() => {
    void run();
  }, [run]);

  const rows = data ? data.rows.filter((r) => !onlyVar || r.varies) : [];
  const x0 = data?.xs[0] ?? 0;
  const x1 = data?.xs[data.xs.length - 1] ?? 1;
  const pos = (x: number) => `${(100 * (x - x0)) / (x1 - x0 || 1)}%`;
  const step = data && data.xs.length > 1 ? (x1 - x0) / (data.xs.length - 1) : 0;
  const band = (iv: [number, number, number, number]) => ({
    left: pos(Math.max(x0, iv[0] - (iv[2] ? step / 2 : 0))),
    width: `calc(${pos(Math.min(x1, iv[1] + (iv[3] ? step / 2 : 0)))} - ${pos(Math.max(x0, iv[0] - (iv[2] ? step / 2 : 0)))})`,
  });

  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={`Etki analizi: ${p.name}${isVec ? ` (${comp})` : ''}`}
      description="Parametre aralık boyunca değiştirilir, diğerleri sabit kalır; her noktada bütün gereksinimler değerlendirilir. Hiçbir şey kaydedilmez."
      wide
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-end gap-2">
          {isVec && (
            <Field label="Bileşen">
              <Segmented<'x' | 'y' | 'z'>
                value={comp}
                onChange={(c) => {
                  setComp(c);
                  setData(null);
                }}
                options={[
                  { value: 'x', label: 'x' },
                  { value: 'y', label: 'y' },
                  { value: 'z', label: 'z' },
                ]}
              />
            </Field>
          )}
          <Field label={`Alt (${p.unit_label ?? ''})`}>
            <Input value={lo} onChange={(e) => setLo(e.target.value)} className="num w-28" inputMode="decimal" />
          </Field>
          <Field label={`Üst (${p.unit_label ?? ''})`}>
            <Input value={hi} onChange={(e) => setHi(e.target.value)} className="num w-28" inputMode="decimal" />
          </Field>
          <Button onClick={() => void run({ lo: num(lo), hi: num(hi) })} disabled={loading}>
            {loading && <Loader2 className="size-3.5 animate-spin" />} Tara
          </Button>
          <label className="ml-auto flex items-center gap-2 pb-2 text-sm text-fg-2">
            <input type="checkbox" checked={onlyVar} onChange={(e) => setOnlyVar(e.target.checked)} />
            Yalnız bu parametreyle değişenler
          </label>
        </div>
        {err && <div className="rounded-lg bg-fail-soft px-3 py-2 text-sm text-fail">{err}</div>}
        {!data && loading && <div className="py-10 text-center text-sm text-fg-3">Taranıyor…</div>}
        {data && (
          <div className={cn('space-y-3', loading && 'opacity-60')}>
            <div className="grid gap-2 text-sm sm:grid-cols-2">
              <Range label="Hepsi geçiyor" tone="pass" ivs={data.all_pass} unit={data.unit_label} />
              <Range label="Hiçbiri kalmıyor" tone="warn" ivs={data.no_fail} unit={data.unit_label} />
            </div>

            <div className="overflow-x-auto">
              <div className="min-w-[560px]">
                <div className="grid grid-cols-[minmax(180px,34%)_1fr] items-end gap-3 pb-1">
                  <div />
                  <div className="relative h-8">
                    {data.all_pass.map((iv, i) => (
                      <div key={`p${i}`} className="absolute top-0 h-2 rounded bg-pass" style={band(iv)} title="hepsi geçiyor" />
                    ))}
                    {data.no_fail.map((iv, i) => (
                      <div key={`n${i}`} className="absolute top-3 h-2 rounded bg-warn/70" style={band(iv)} title="hiçbiri kalmıyor" />
                    ))}
                    <div className="absolute top-0 bottom-0 w-px bg-fg" style={{ left: pos(data.current) }} />
                    <div className="num absolute top-5 -translate-x-1/2 text-[10px] font-semibold" style={{ left: pos(data.current) }}>
                      {nf(data.current)}
                    </div>
                  </div>
                </div>
                <div className="space-y-1">
                  {rows.map((r) => (
                    <div key={r.id} className="grid grid-cols-[minmax(180px,34%)_1fr] items-center gap-3">
                      <button
                        onClick={() => {
                          onClose();
                          go('requirements', { id: r.id });
                        }}
                        className={cn('truncate text-left text-xs hover:text-accent', !r.varies && 'text-fg-3')}
                        title={r.title}
                      >
                        <span className="mr-1 font-mono text-[10px] text-fg-3">{r.gate}</span>
                        {r.title}
                      </button>
                      <div className="relative flex h-5 overflow-hidden rounded">
                        {r.statuses.map((s, i) => (
                          <div
                            key={i}
                            className={cn('h-full flex-1 border-r border-panel last:border-r-0', CELL[STATUS[s].tone])}
                            title={`${nf(data.xs[i])} ${data.unit_label}: ${STATUS[s].label}${r.values[i] !== null ? ` (${nf(r.values[i])} ${r.unit_label})` : ''}`}
                          />
                        ))}
                        <div className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-fg" style={{ left: pos(data.current) }} />
                      </div>
                    </div>
                  ))}
                  {rows.length === 0 && (
                    <div className="py-6 text-center text-sm text-fg-3">Bu aralıkta hiçbir gereksinimin durumu değişmiyor.</div>
                  )}
                </div>
                <div className="num mt-1 grid grid-cols-[minmax(180px,34%)_1fr] gap-3 text-[10px] text-fg-3">
                  <div />
                  <div className="flex justify-between">
                    <span>
                      {nf(x0)} {data.unit_label}
                    </span>
                    <span>
                      {nf((x0 + x1) / 2)} {data.unit_label}
                    </span>
                    <span>
                      {nf(x1)} {data.unit_label}
                    </span>
                  </div>
                </div>
              </div>
            </div>
            <div className="flex flex-wrap gap-3 text-[11px] text-fg-3">
              {(['pass', 'warn', 'fail', 'info'] as const).map((s) => (
                <span key={s} className="flex items-center gap-1">
                  <span className={cn('size-2.5 rounded-sm', CELL[STATUS[s].tone])} /> {STATUS[s].label}
                </span>
              ))}
              <span>· dikey çizgi: mevcut değer · {data.evaluations} analiz</span>
            </div>
          </div>
        )}
      </div>
    </Dialog>
  );
}

function Range({ label, tone, ivs, unit }: { label: string; tone: string; ivs: Sweep['all_pass']; unit: string }) {
  return (
    <div className={cn('rounded-lg px-3 py-2', tone === 'pass' ? 'bg-pass-soft' : 'bg-warn-soft')}>
      <div className="text-xs text-fg-2">{label}</div>
      <div className="num font-medium">
        {ivs.length === 0
          ? 'Taranan aralıkta yok'
          : ivs.map((iv) => `${nf(iv[0])} … ${nf(iv[1])}`).join(' ve ')}{' '}
        {ivs.length > 0 && <span className="text-xs font-normal text-fg-3">{unit}</span>}
      </div>
      {ivs.some((iv) => iv[2] || iv[3]) && (
        <div className="text-[11px] text-fg-3">Aralık, taramanın kenarına dayanıyor; gerçek sınır daha ötede olabilir.</div>
      )}
    </div>
  );
}
