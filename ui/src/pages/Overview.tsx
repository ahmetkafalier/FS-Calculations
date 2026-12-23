import { ArrowRight, Lock } from 'lucide-react';

import { Badge, Card, CardHeader, cn, DOT, StatusBadge } from '../components/ui';
import { GATES, MODULE_STATUS, nf, STATUS, worst } from '../lib/format';
import { go } from '../lib/router';
import { useStore } from '../lib/store';
import type { OutputRow, RequirementResult, Status } from '../lib/types';

const KEY: { id: string; label: string; hint?: string }[] = [
  { id: 'steady_state_balance.understeer_gradient', label: 'Understeer gradyanı K', hint: 'negatif = oversteer' },
  { id: 'steady_state_balance.limit_balance', label: 'Limit dengesi', hint: 'arka − ön aks limiti' },
  { id: 'steady_state_balance.lateral_limit', label: 'Mekanik yanal limit' },
  { id: 'aero_performance.skidpad_lateral_acceleration', label: 'Skidpad yanal ivmesi', hint: 'aero dahil' },
  { id: 'aero_performance.skidpad_lap_time', label: 'Skidpad tur süresi' },
  { id: 'acceleration.time', label: '75 m hızlanma' },
  { id: 'powertrain.top_speed', label: 'Azami hız' },
  { id: 'braking.max_deceleration', label: 'Azami yavaşlama' },
  { id: 'corner_entry.limit_balance', label: 'Frenle giriş dengesi', hint: '0,5 g frende' },
  { id: 'steering_effort.steering_wheel_torque', label: 'Simit torku', hint: 'hedef ivmede' },
  { id: 'mass_budget.mass_total', label: 'Entegre kütle' },
  { id: 'endurance.fuel_volume', label: 'Dayanıklılık yakıtı' },
];

const TILE: Record<string, string> = {
  pass: 'border-pass/30 bg-pass-soft',
  warn: 'border-warn/40 bg-warn-soft',
  fail: 'border-fail/40 bg-fail-soft',
  info: 'border-info/30 bg-info-soft',
  ne: 'border-ne/40 bg-ne-soft',
  muted: 'border-line bg-panel-2',
};

export default function Overview() {
  const { evaluation, summary, params, gates } = useStore();
  if (!evaluation) return null;
  const req = evaluation.requirements;
  const byGate = new Map<string, RequirementResult[]>();
  for (const r of req.results) byGate.set(r.gate, [...(byGate.get(r.gate) ?? []), r]);
  const outputs = new Map<string, OutputRow>();
  for (const m of evaluation.analysis.modules) for (const o of m.outputs) outputs.set(o.id, o);
  const problems = req.results.filter((r) => ['fail', 'not_evaluated', 'warn'].includes(r.status));
  const mods = evaluation.analysis.modules;
  const sources = params.reduce<Record<string, number>>((a, p) => {
    const k = p.source ?? 'missing';
    return { ...a, [k]: (a[k] ?? 0) + 1 };
  }, {});
  const placeholders = params.filter((p) => p.source === 'placeholder');
  const lockedSet = new Set(gates?.locked ?? []);
  const missing = params.filter((p) => p.missing && (p.used_by?.length ?? 0) > 0);
  const blocked = mods.filter((m) => m.status === 'failed' || m.status === 'blocked');
  const provisional = req.results.filter((r) => r.provisional?.length);

  return (
    <div className="space-y-5">
      {missing.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-warn/40 bg-warn/5 px-4 py-3 text-sm">
          <div className="flex-1">
            <span className="font-medium">
              {missing.length} parametre girilmedi; {blocked.length}/{mods.length} hesap modülü çalışamıyor.
            </span>{' '}
            <span className="text-fg-2">
              Eksik değer yerine varsayılan kullanılmaz. Değerleri gir, bir Gate VD projesi içe aktar ya da
              Projeler sayfasından lastik dosyası ve yer tutucu ekle.
            </span>
          </div>
          <button
            onClick={() => go('parameters', { group: 'missing' })}
            className="rounded-md border border-line bg-panel px-2.5 py-1 text-xs hover:border-accent/50"
          >
            Girilmemişlere git
          </button>
        </div>
      )}
      {placeholders.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-fail/40 bg-fail/5 px-4 py-3 text-sm">
          <div className="flex-1">
            <span className="font-medium">
              {placeholders.length} parametre yer tutucu; {provisional.length} gereksinim sonucu geçici.
            </span>{' '}
            <span className="text-fg-2">
              Bu değerler gerçek veri değil, akışı çalıştırmak için kondu. Geçici sonuçlar tasarım kararına dayanak olmaz;
              gerçek değerleri girince kendiliğinden güncellenir.
            </span>
          </div>
          <button
            onClick={() => go('parameters', { id: placeholders[0].id })}
            className="rounded-md border border-line bg-panel px-2.5 py-1 text-xs hover:border-accent/50"
          >
            Yer tutuculara git
          </button>
        </div>
      )}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {(['pass', 'warn', 'fail', 'info', 'not_evaluated', 'not_applicable'] as Status[]).map((s) => (
          <button
            key={s}
            onClick={() => go('requirements', { status: s })}
            className="rounded-xl border border-line bg-panel px-4 py-3 text-left hover:border-accent/50"
          >
            <div className="flex items-center gap-1.5 text-xs text-fg-2">
              <span className={cn('size-2 rounded-full', DOT[STATUS[s].tone])} />
              {STATUS[s].label}
            </div>
            <div className="num mt-1 text-2xl font-semibold">{req.counts[s] ?? 0}</div>
          </button>
        ))}
      </div>

      <Card>
        <CardHeader
          title="Gate durumu"
          sub={`${req.results.length} gereksinim · analiz ${evaluation.analysis.analysis_id.slice(0, 8)} · revizyon ${req.project_revision}`}
        />
        <div className="space-y-4 p-4">
          {GATES.map((d) => (
            <div key={d.dept}>
              <div className="mb-2 text-xs font-medium text-fg-3">{d.dept}</div>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
                {d.gates.map((g) => {
                  const rs = byGate.get(g.id) ?? [];
                  const w = rs.length ? worst(rs.map((r) => r.status)) : null;
                  const tone = w ? STATUS[w].tone : 'muted';
                  return (
                    <button
                      key={g.id}
                      onClick={() => go('gates', { gate: g.id })}
                      title={`${g.id} · ${g.name}`}
                      className={cn('rounded-lg border px-3 py-2.5 text-left transition hover:brightness-[0.98]', TILE[tone])}
                    >
                      <div className="flex items-center justify-between">
                        <span className="flex items-center gap-1 font-mono text-xs font-semibold">
                          {g.id}
                          {lockedSet.has(g.id) && <Lock className="size-3 text-fg-3" aria-label="kilitli" />}
                        </span>
                        {w && <span className={cn('size-2 rounded-full', DOT[tone])} />}
                      </div>
                      <div className="mt-1 truncate text-xs text-fg-2">{g.name}</div>
                      <div className="num mt-1 text-[11px] text-fg-3">
                        {rs.length ? `${rs.filter((r) => r.status === 'pass').length}/${rs.length} geçti` : 'Faz 3'}
                        {rs.some((r) => r.provisional?.length) && (
                          <span className="text-fail"> · {rs.filter((r) => r.provisional?.length).length} geçici</span>
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader title="Temel sonuçlar" sub="Hesap modüllerinin çıktılarından" right={<LinkBtn to="results" />} />
          <div className="grid grid-cols-2 sm:grid-cols-3">
            {KEY.map((k) => {
              const o = outputs.get(k.id);
              return (
                <button
                  key={k.id}
                  onClick={() => go('results', { module: k.id.split('.')[0] })}
                  className="border-b border-line px-4 py-3 text-left odd:border-r hover:bg-panel-2 sm:[&:not(:nth-child(3n))]:border-r"
                >
                  <div className="text-xs text-fg-2">{k.label}</div>
                  <div className="num mt-0.5 text-lg font-semibold">
                    {o ? nf(o.display_value) : '—'}
                    <span className="ml-1 text-xs font-normal text-fg-3">{o?.unit_label}</span>
                  </div>
                  {k.hint && <div className="text-[11px] text-fg-3">{k.hint}</div>}
                </button>
              );
            })}
          </div>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader title="Dikkat gerekenler" sub={`${problems.length} gereksinim`} right={<LinkBtn to="requirements" />} />
          <div className="divide-y divide-line">
            {problems.length === 0 && <div className="px-4 py-6 text-sm text-fg-3">Kalan ya da uyarı veren gereksinim yok.</div>}
            {problems.slice(0, 8).map((r) => (
              <button
                key={r.id}
                onClick={() => go('requirements', { id: r.id })}
                className="block w-full px-4 py-2.5 text-left hover:bg-panel-2"
              >
                <div className="flex items-center gap-2">
                  <StatusBadge status={r.status} />
                  <span className="font-mono text-[11px] text-fg-3">{r.gate}</span>
                </div>
                <div className="mt-1 text-sm">{r.title}</div>
                <div className="mt-0.5 line-clamp-2 text-xs text-fg-3">{r.message}</div>
              </button>
            ))}
          </div>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader title="Hesap modülleri" sub={`${mods.length} modül`} right={<LinkBtn to="results" />} />
          <div className="flex flex-wrap gap-1.5 p-4">
            {mods.map((m) => (
              <button key={m.module_id} onClick={() => go('results', { module: m.module_id })}>
                <Badge tone={MODULE_STATUS[m.status].tone} className="font-mono">
                  {m.module_id}
                </Badge>
              </button>
            ))}
          </div>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader title="Veri kaynakları" sub={`${params.length} parametre · ${summary?.unmapped_raw ?? 0} ham Gate VD değeri`} />
          <div className="space-y-2 p-4">
            {Object.entries(sources).map(([k, n]) => (
              <div key={k} className="flex items-center gap-3 text-sm">
                <span className="w-32 text-fg-2">{SRC[k] ?? k}</span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-panel-2">
                  <div className="h-full rounded-full bg-accent" style={{ width: `${(100 * n) / params.length}%` }} />
                </div>
                <span className="num w-8 text-right text-fg-3">{n}</span>
              </div>
            ))}
            {!sources.measured && (
              <p className="pt-1 text-xs text-fg-3">
                Ölçülmüş değer yok. Ölçüm geldikçe parametreyi güncelle ve kaynağını "Ölçülmüş" yap.
              </p>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}

const SRC: Record<string, string> = {
  measured: 'Ölçülmüş',
  calculated: 'Hesaplanmış',
  estimated: 'Tahmini',
  design_target: 'Tasarım hedefi',
  imported: 'İçe aktarılmış',
  placeholder: 'Yer tutucu',
  missing: 'Girilmemiş',
};

function LinkBtn({ to }: { to: 'results' | 'requirements' }) {
  return (
    <button onClick={() => go(to)} className="flex items-center gap-1 text-xs text-accent hover:underline">
      Tümü <ArrowRight className="size-3" />
    </button>
  );
}
