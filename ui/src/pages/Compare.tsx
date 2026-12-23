import { Fragment, useEffect, useMemo, useState, type ReactNode } from 'react';

import { Badge, Card, CardHeader, cn, DOT, Empty, Mono, Segmented, StatusBadge } from '../components/ui';
import { fmtValue, GATE_NAME, nf, STATUS } from '../lib/format';
import { go } from '../lib/router';
import { useStore } from '../lib/store';
import type { Comparison } from '../lib/types';

type ReqFilter = 'status' | 'value' | 'all';

export default function Compare() {
  const st = useStore();
  const all = st.scenarios.length ? st.scenarios : [{ id: 'base', name: 'Temel', overrides: 0, description: '', override_ids: [] }];
  const [sel, setSel] = useState<string[]>(() => all.slice(0, 4).map((s) => s.id));
  const [data, setData] = useState<Comparison | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [rf, setRf] = useState<ReqFilter>('status');
  const [onlyDiff, setOnlyDiff] = useState(true);

  useEffect(() => {
    // senaryo listesi sonradan gelirse seçimi tamamla
    setSel((s) => (s.length <= 1 && all.length > 1 ? all.slice(0, 4).map((x) => x.id) : s.filter((id) => all.some((a) => a.id === id))));
  }, [st.scenarios]);

  useEffect(() => {
    if (!st.backend || sel.length === 0) return;
    let live = true;
    setLoading(true);
    setErr(null);
    st.backend
      .compare(st.units, sel)
      .then((d) => live && setData(d))
      .catch((e: Error) => live && setErr(e.message))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [st.backend, st.units, sel, st.evaluation]);

  const toggle = (id: string) =>
    setSel((s) => (s.includes(id) ? (s.length > 1 ? s.filter((x) => x !== id) : s) : s.length < 6 ? [...s, id] : s));

  const reqs = useMemo(
    () =>
      (data?.requirements ?? []).filter((r) =>
        rf === 'status' ? r.status_differs : rf === 'value' ? r.value_differs : true,
      ),
    [data, rf],
  );
  const outs = useMemo(() => (data?.outputs ?? []).filter((o) => !onlyDiff || o.differs), [data, onlyDiff]);
  const n = data?.scenarios.length ?? 0;

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader
          title="Karşılaştırılacak senaryolar"
          sub="İlk seçilen referanstır; farklar ona göre hesaplanır. En fazla altı senaryo."
        />
        <div className="flex flex-wrap gap-2 p-4">
          {all.map((s) => {
            const on = sel.includes(s.id);
            return (
              <button
                key={s.id}
                onClick={() => toggle(s.id)}
                className={cn(
                  'rounded-lg border px-3 py-1.5 text-left text-sm',
                  on ? 'border-accent bg-accent-soft text-accent' : 'border-line bg-panel text-fg-2 hover:bg-panel-2',
                )}
              >
                <div className="font-medium">
                  {on && <span className="mr-1 font-mono text-xs">{sel.indexOf(s.id) + 1}</span>}
                  {s.id === 'base' ? 'Temel set' : s.name}
                </div>
                <div className="text-[11px] opacity-80">{s.id === 'base' ? 'referans set' : `${s.overrides} fark`}</div>
              </button>
            );
          })}
          {all.length === 1 && (
            <p className="self-center text-sm text-fg-3">
              Henüz senaryo yok. Başlıktaki + ile bir senaryo oluştur, parametrelerini değiştir, sonra burada karşılaştır.
            </p>
          )}
        </div>
      </Card>

      {err && <div className="rounded-lg bg-fail-soft px-4 py-2 text-sm text-fail">{err}</div>}
      {!data && loading && <div className="py-16 text-center text-sm text-fg-3">Senaryolar hesaplanıyor…</div>}

      {data && (
        <div className={cn('space-y-4 transition-opacity', loading && 'opacity-60')}>
          <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${Math.min(n, 3)}, minmax(0, 1fr))` }}>
            {data.scenarios.map((s, i) => (
              <Card key={s.id} className={cn(i === 0 && 'border-accent/40')}>
                <div className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-fg-3">{i + 1}</span>
                    <span className="truncate text-sm font-semibold">{s.id === 'base' ? 'Temel set' : s.name}</span>
                    {i === 0 && <Badge tone="accent">referans</Badge>}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {(['pass', 'warn', 'fail', 'not_evaluated'] as const).map(
                      (k) =>
                        (s.counts[k] > 0 || k === 'pass') && (
                          <Badge key={k} tone={STATUS[k].tone}>
                            {STATUS[k].label} {s.counts[k]}
                          </Badge>
                        ),
                    )}
                  </div>
                  <div className="mt-2 text-[11px] text-fg-3">
                    {s.id === 'base' ? 'temel parametre seti' : `${s.overrides} parametre farkı`} · analiz{' '}
                    <Mono>{s.analysis_id.slice(0, 8)}</Mono>
                  </div>
                </div>
              </Card>
            ))}
          </div>

          <Card className="overflow-hidden">
            <CardHeader title="Parametre farkları" sub={`${data.parameters.length} parametre senaryolar arasında farklı`} />
            {data.parameters.length === 0 ? (
              <Empty>Seçilen senaryoların parametreleri aynı.</Empty>
            ) : (
              <Table heads={data.scenarios.map((s) => (s.id === 'base' ? 'Temel' : s.name))}>
                {data.parameters.map((p) => (
                  <tr key={p.id} className="hover:bg-panel-2/60">
                    <td className="px-4 py-2">
                      <button className="text-left hover:text-accent" onClick={() => go('parameters', { id: p.id })}>
                        {p.name}
                      </button>
                      <div>
                        <Mono>{p.id}</Mono>
                      </div>
                    </td>
                    {p.values.map((v, i) => (
                      <td key={i} className={cn('num px-3 py-2 text-right', v.overridden && 'font-semibold text-accent')}>
                        {fmtValue(v.display_value)} <span className="font-normal text-fg-3">{p.unit_label}</span>
                      </td>
                    ))}
                  </tr>
                ))}
              </Table>
            )}
          </Card>

          <Card className="overflow-hidden">
            <CardHeader
              title="Gereksinimler"
              sub={`${reqs.length} / ${data.requirements.length} gösteriliyor`}
              right={
                <Segmented<ReqFilter>
                  value={rf}
                  onChange={setRf}
                  options={[
                    { value: 'status', label: 'Durumu değişen' },
                    { value: 'value', label: 'Değeri değişen' },
                    { value: 'all', label: 'Tümü' },
                  ]}
                />
              }
            />
            {reqs.length === 0 ? (
              <Empty>
                {rf === 'status' ? 'Hiçbir gereksinimin durumu değişmiyor.' : 'Hiçbir gereksinimin değeri değişmiyor.'}
              </Empty>
            ) : (
              <Table heads={data.scenarios.map((s) => (s.id === 'base' ? 'Temel' : s.name))}>
                {reqs.map((r) => (
                  <tr key={r.id} className={cn('hover:bg-panel-2/60', r.status_differs && 'bg-warn-soft/30')}>
                    <td className="px-4 py-2">
                      <button className="text-left hover:text-accent" onClick={() => go('requirements', { id: r.id })}>
                        <span className="mr-1.5 font-mono text-[11px] text-fg-3" title={GATE_NAME[r.gate]}>
                          {r.gate}
                        </span>
                        {r.title}
                      </button>
                    </td>
                    {r.cells.map((c, i) => (
                      <td key={i} className="px-3 py-2 text-right whitespace-nowrap">
                        <div className="flex items-center justify-end gap-2">
                          <span className="num text-sm">
                            {nf(c.display_value)} <span className="text-fg-3">{r.unit_label}</span>
                          </span>
                          {r.status_differs ? (
                            <StatusBadge status={c.status} />
                          ) : (
                            <span title={STATUS[c.status].label} className={cn('size-2 rounded-full', DOT[STATUS[c.status].tone])} />
                          )}
                        </div>
                      </td>
                    ))}
                  </tr>
                ))}
              </Table>
            )}
          </Card>

          <Card className="overflow-hidden">
            <CardHeader
              title="Hesap çıktıları"
              sub={`${outs.length} çıktı · fark referansa göre`}
              right={
                <Segmented<'diff' | 'all'>
                  value={onlyDiff ? 'diff' : 'all'}
                  onChange={(v) => setOnlyDiff(v === 'diff')}
                  options={[
                    { value: 'diff', label: 'Yalnız değişenler' },
                    { value: 'all', label: 'Tümü' },
                  ]}
                />
              }
            />
            {outs.length === 0 ? (
              <Empty>Seçilen senaryolarda hiçbir çıktı değişmiyor.</Empty>
            ) : (
              <Table heads={data.scenarios.map((s, i) => (i === 0 ? (s.id === 'base' ? 'Temel' : s.name) : `${s.id === 'base' ? 'Temel' : s.name} (Δ)`))}>
                {outs.map((o, k) => {
                  const newMod = k === 0 || outs[k - 1].module_id !== o.module_id;
                  const ref = o.values[0];
                  return (
                    <Fragment key={o.id}>
                      {newMod && (
                        <tr className="bg-panel-2">
                          <td colSpan={n + 1} className="px-4 py-1.5 font-mono text-xs font-semibold text-fg-2">
                            <button onClick={() => go('results', { module: o.module_id })} className="hover:text-accent">
                              {o.module_id}
                            </button>
                          </td>
                        </tr>
                      )}
                      <tr className="hover:bg-panel-2/60">
                        <td className="px-4 py-1.5">
                          <Mono className="text-fg-2">{o.id.split('.')[1]}</Mono>
                          {o.description && <div className="text-[11px] text-fg-3">{o.description}</div>}
                        </td>
                        {o.values.map((v, i) => (
                          <td key={i} className="num px-3 py-1.5 text-right whitespace-nowrap">
                            {nf(v, 5)} <span className="text-fg-3">{o.unit_label}</span>
                            {i > 0 && v !== null && ref !== null && v !== ref && (
                              <div className={cn('text-[11px]', v > ref ? 'text-info' : 'text-warn')}>
                                {v > ref ? '+' : ''}
                                {nf(v - ref, 3)}
                                {ref !== 0 && ` (${v > ref ? '+' : ''}${nf((100 * (v - ref)) / Math.abs(ref), 2)}%)`}
                              </div>
                            )}
                          </td>
                        ))}
                      </tr>
                    </Fragment>
                  );
                })}
              </Table>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}

function Table({ heads, children }: { heads: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-line bg-panel-2 text-xs text-fg-3">
          <tr>
            <th className="px-4 py-2 text-left font-medium" />
            {heads.map((h, i) => (
              <th key={i} className="px-3 py-2 text-right font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">{children}</tbody>
      </table>
    </div>
  );
}
