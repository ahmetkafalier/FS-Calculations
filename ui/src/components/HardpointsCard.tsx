import { lazy, Suspense, useEffect, useMemo, useState } from 'react';

import { fmtValue, nf } from '../lib/format';
import { hardpointCsv } from '../lib/hardpointTable';
import { go } from '../lib/router';
import { useStore } from '../lib/store';
import type { Poses } from '../lib/types';
import type { PickedPoint } from './Hardpoints3D';
import { Badge, Button, Card, CardHeader } from './ui';

const Hardpoints3D = lazy(() => import('./Hardpoints3D'));
const PasteHardpointsDialog = lazy(() => import('./PasteHardpointsDialog'));

function downloadCsv(text: string, name: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const NAMES: Record<string, string> = {
  lower_front_pivot: 'Alt salıncak ön iç mafsal',
  lower_rear_pivot: 'Alt salıncak arka iç mafsal',
  lower_ball_joint: 'Alt rotil',
  upper_front_pivot: 'Üst salıncak ön iç mafsal',
  upper_rear_pivot: 'Üst salıncak arka iç mafsal',
  upper_ball_joint: 'Üst rotil',
  tie_rod_inner: 'Rot / toe link iç ucu',
  tie_rod_outer: 'Rot / toe link dış ucu',
  pushrod_inner: 'Pushrod iç ucu (rocker)',
  pushrod_outer: 'Pushrod dış ucu',
  rocker_pivot: 'Rocker pivotu',
  rocker_axis_point: 'Rocker ekseni ikinci nokta',
  damper_rocker: 'Yay-damper rocker ucu',
  damper_chassis: 'Yay-damper şasi ucu',
};

/** Radyan → derece, sayısal gürültü (< 1e-6°) sıfır gösterilir. */
const deg = (r: number) => {
  const d = (r * 180) / Math.PI;
  return nf(Math.abs(d) < 1e-6 ? 0 : d, 3);
};

/** Bekleyen sert nokta değişiklikleri → SI (m). Vektörler mm ya da m ise, seçenekler (pushrod bağlantısı) olduğu gibi. */
function overridesFrom(pending: ReturnType<typeof useStore>['pending']): Record<string, number[] | string> {
  const out: Record<string, number[] | string> = {};
  for (const c of pending) {
    if (!c.id.startsWith('hardpoints.') || c.remove) continue;
    if (typeof c.value === 'string') {
      out[c.id] = c.value;
      continue;
    }
    if (!Array.isArray(c.value)) continue;
    const k = c.unit === 'mm' ? 1e-3 : c.unit === 'm' ? 1 : null;
    if (k !== null) out[c.id] = c.value.map((x) => x * k);
  }
  return out;
}

/** 3B sert nokta görünümü: tekerlek yolu kaydırıcısı, ayna, nokta seçimi, bekleyen değişiklik önizlemesi. */
export default function HardpointsCard({ onParameters = false }: { onParameters?: boolean }) {
  const st = useStore();
  const overrides = useMemo(() => overridesFrom(st.pending), [st.pending]);
  const key = JSON.stringify(overrides);
  const [data, setData] = useState<Poses | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [idx, setIdx] = useState<number | null>(null);
  const [mirror, setMirror] = useState(true);
  const [picked, setPicked] = useState<PickedPoint | null>(null);
  const [loadCase, setLoadCase] = useState<string | null>(null);
  const [paste, setPaste] = useState(false);
  const live = st.backend?.mode === 'live';

  useEffect(() => {
    if (!st.backend) return;
    let live = true;
    st.backend
      .poses(st.scenario, overrides)
      .then((d) => {
        if (!live) return;
        setData(d);
        setErr(null);
      })
      .catch((e: Error) => live && setErr(e.message));
    return () => {
      live = false;
    };
    // overrides içeriği key ile izleniyor
  }, [st.backend, st.scenario, st.evaluation, key]);

  if (err) return null;
  if (!data) return null;
  const n = data.z_mm.length;
  const z0 = data.z_mm.indexOf(0);
  // yükler statik konumda hesaplanır; yük görünümünde kaydırıcı sıfıra kilitlenir
  const i = loadCase ? z0 : (idx ?? z0);
  const cases = (data.front.loads ?? data.rear.loads)?.cases ?? [];
  const z = data.z_mm[i];
  const nOver = Object.keys(overrides).length;
  const prov = (['front', 'rear'] as const).filter((a) => data[a].provisional.length || data[a].rocker?.provisional.length);
  const pose = picked ? data[picked.axle].poses[i] : null;
  const pickedNow =
    picked && pose && (picked.name in pose)
      ? ((pose as unknown as Record<string, number[]>)[picked.name] ?? picked.position)
      : picked?.position;

  return (
    <Card>
      <CardHeader
        title="3B görünüm: sert noktalar"
        sub="Sol köşeler; sağ taraf ayna. Sürükle: döndür · tekerlek: yakınlaştır · sağ tuş: kaydır · noktaya tıkla: koordinat."
        right={
          <div className="flex flex-wrap items-center justify-end gap-1.5">
            <Button
              size="sm"
              variant="ghost"
              title="Mevcut sert noktalar; Excel'de doldurup geri yapıştırılabilir"
              onClick={() => downloadCsv(hardpointCsv(st.params), 'sert_noktalar.csv')}
            >
              CSV şablonu
            </Button>
            {live && (
              <Button size="sm" variant="outline" onClick={() => setPaste(true)}>
                Tablodan yapıştır
              </Button>
            )}
            {nOver > 0 && <Badge tone="accent">{nOver} bekleyen değişiklik önizleniyor</Badge>}
            {prov.length > 0 && <Badge tone="fail">Geçici: {prov.map((a) => (a === 'front' ? 'ön' : 'arka')).join(', ')} yer tutucu</Badge>}
          </div>
        }
      />
      {paste && (
        <Suspense fallback={null}>
          <PasteHardpointsDialog open={paste} onClose={() => setPaste(false)} />
        </Suspense>
      )}
      <div className="space-y-3 p-4">
        {st.pending.length > 0 && !onParameters && (
          <div className="flex flex-wrap items-center gap-3 rounded-lg border border-accent/40 bg-accent-soft px-3 py-2 text-sm">
            <span className="flex-1">
              <span className="font-medium">{st.pending.length} bekleyen değişiklik henüz kaydedilmedi.</span>{' '}
              <span className="text-fg-2">Görünümde önizleniyor; kaydetmek için sebep ister.</span>
            </span>
            <Button size="sm" variant="primary" onClick={() => go('parameters', { group: 'hardpoints' })}>
              Kaydetmeye git
            </Button>
          </div>
        )}
        <Suspense fallback={<div className="h-[440px] rounded-lg bg-panel-2" />}>
          <Hardpoints3D
            data={data}
            poseIndex={i}
            showMirror={mirror}
            selected={picked ? `${picked.axle}:${picked.name}` : null}
            onPick={setPicked}
            loadCase={loadCase}
          />
        </Suspense>
        {cases.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="text-fg-2">Bağlantı yükleri</span>
            <div className="flex overflow-hidden rounded-md border border-line" role="group" aria-label="Yük durumu">
              {[{ id: null as string | null, name: 'Gösterme' }, ...cases].map((c) => (
                <button
                  key={c.id ?? 'yok'}
                  type="button"
                  aria-pressed={loadCase === c.id}
                  onClick={() => setLoadCase(c.id)}
                  className={
                    'px-2.5 py-1 text-xs ' + (loadCase === c.id ? 'bg-accent text-white' : 'hover:bg-panel-2')
                  }
                >
                  {c.id === null ? c.name : CASE_SHORT[c.id] ?? c.name}
                </button>
              ))}
            </div>
            {loadCase && (
              <span className="text-xs text-fg-2">
                <span className="font-medium text-[#dc2626]">kırmızı: çekme</span> ·{' '}
                <span className="font-medium text-[#2563eb]">mavi: basma</span> · kalınlık |F| ile · statik konum
              </span>
            )}
          </div>
        )}
        {loadCase && <LoadTable data={data} loadCase={loadCase} />}
        {data.loads_note && <p className="text-xs text-warn">{data.loads_note}</p>}
        <div className="flex flex-wrap items-center gap-4 text-sm">
          <label className="flex min-w-64 flex-1 items-center gap-3">
            <span className="whitespace-nowrap text-fg-2">Tekerlek yolu</span>
            <input
              type="range"
              min={0}
              max={n - 1}
              value={i}
              disabled={!!loadCase}
              title={loadCase ? 'Yükler statik konumda; kaydırmak için yük görünümünü kapat' : undefined}
              onChange={(e) => setIdx(Number(e.target.value))}
              className="flex-1"
              aria-label="Tekerlek yolu"
            />
            <span className="num w-20 text-right">{z > 0 ? `+${z}` : z} mm</span>
          </label>
          <label className="flex items-center gap-2 text-fg-2">
            <input type="checkbox" checked={mirror} onChange={(e) => setMirror(e.target.checked)} /> Sağ taraf (ayna)
          </label>
        </div>
        <div className="grid gap-2 text-xs text-fg-2 sm:grid-cols-2">
          {(['front', 'rear'] as const).map((a) => {
            const p = data[a].poses[i];
            return (
              <div key={a} className="rounded-lg bg-panel-2 px-3 py-2">
                <span className="font-medium text-fg">{a === 'front' ? 'Ön' : 'Arka'} köşe</span>{' '}
                {data[a].error ? (
                  <span className="text-warn">çizilemedi: {data[a].error}</span>
                ) : p ? (
                  <>
                    toe {deg(p.toe)}°, kamber {deg(p.camber)}° (+ toe-out, + üst dışa)
                    {p.motion_ratio != null && <>, MR {nf(p.motion_ratio, 3)}</>}
                    {data[a].pushrod_mount && (
                      <span className={data[a].pushrod_mount_assumed ? 'text-warn' : undefined}>
                        {' '}
                        · pushrod: {fmtValue(data[a].pushrod_mount)}
                        {data[a].pushrod_mount_assumed && ' (girilmedi, varsayıldı)'}
                      </span>
                    )}
                    {data[a].rocker?.error && <span className="text-fg-3"> · rocker: {data[a].rocker!.error}</span>}
                  </>
                ) : (
                  <span className="text-warn">bu tekerlek yolunda mekanizma kapanmıyor</span>
                )}
              </div>
            );
          })}
        </div>
        {picked && pickedNow && (
          <div className="flex flex-wrap items-center gap-3 rounded-lg border border-line px-3 py-2 text-sm">
            <span className="font-medium">
              {picked.axle === 'front' ? 'Ön' : 'Arka'} · {NAMES[picked.name] ?? picked.name}
            </span>
            <span className="num text-fg-2">
              x {nf(pickedNow[0] * 1e3, 5)} · y {nf(pickedNow[1] * 1e3, 5)} · z {nf(pickedNow[2] * 1e3, 5)} mm
              {z !== 0 && (picked.name in (data[picked.axle].poses[i] ?? {})) && ` (tekerlek yolu ${z} mm)`}
            </span>
            <span className="flex-1" />
            {picked.paramId && (
              <Button size="sm" variant="outline" onClick={() => go('parameters', { id: picked.paramId! })}>
                Parametreye git
              </Button>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}

const CASE_SHORT: Record<string, string> = { cornering: 'Viraj', braking: 'Fren', bump: 'Tümsek' };

/** Seçili yük durumunda ön ve arka köşe eleman kuvvetleri (N; + çekme, − basma). */
function LoadTable({ data, loadCase }: { data: Poses; loadCase: string }) {
  const f = data.front.loads;
  const r = data.rear.loads;
  const rows = [
    ['lower_front', 'Alt salıncak ön kolu'],
    ['lower_rear', 'Alt salıncak arka kolu'],
    ['upper_front', 'Üst salıncak ön kolu'],
    ['upper_rear', 'Üst salıncak arka kolu'],
    ['tie_rod', 'Rot / toe link'],
    ['pushrod', 'Pushrod'],
  ] as const;
  // |F| < 1 mN sayısal gürültüdür (simetrik geometride sıfır olması gereken kuvvet): 0 ve nötr gösterilir
  const cell = (v: number | undefined) =>
    v === undefined ? (
      <span className="text-fg-3">—</span>
    ) : Math.abs(v) < 1e-3 ? (
      <span className="text-fg-3">0</span>
    ) : (
      <span className={v >= 0 ? 'text-[#dc2626]' : 'text-[#2563eb]'}>
        {v > 0 ? '+' : ''}
        {nf(v, 4)}
      </span>
    );
  const name = (f ?? r)?.cases.find((c) => c.id === loadCase)?.name ?? loadCase;
  // yay-damper: pushrod kuvveti × rocker kuvvet oranı (statik konum, K-021)
  const force = (ax: Poses['front'], L: typeof f, m: string) => {
    if (m !== 'damper') return L?.forces[loadCase]?.[m];
    const fp = L?.forces[loadCase]?.pushrod;
    const k = ax.rocker?.error ? undefined : ax.rocker?.force_ratio;
    return fp === undefined || k === undefined ? undefined : k * fp;
  };
  return (
    <div className="overflow-x-auto rounded-lg border border-line">
      <table className="w-full text-sm">
        <caption className="px-3 py-2 text-left text-xs text-fg-2">
          {name}: eleman eksenel kuvvetleri, N (+ çekme, − basma)
        </caption>
        <thead className="bg-panel-2 text-xs text-fg-2">
          <tr>
            <th className="px-3 py-1.5 text-left font-medium">Eleman</th>
            <th className="px-3 py-1.5 text-right font-medium">
              Ön köşe
              {f?.provisional.length || data.front.rocker?.provisional.length ? <span className="ml-1 text-fail">(geçici)</span> : null}
            </th>
            <th className="px-3 py-1.5 text-right font-medium">
              Arka köşe
              {r?.provisional.length || data.rear.rocker?.provisional.length ? <span className="ml-1 text-fail">(geçici)</span> : null}
            </th>
          </tr>
        </thead>
        <tbody className="num">
          {[...rows, ['damper', 'Yay-damper (rocker oranıyla)'] as const].map(([m, label]) => (
            <tr key={m} className="border-t border-line">
              <td className="px-3 py-1.5">{label}</td>
              <td className="px-3 py-1.5 text-right">{cell(force(data.front, f, m))}</td>
              <td className="px-3 py-1.5 text-right">{cell(force(data.rear, r, m === 'tie_rod' ? 'toe_link' : m))}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {(!f || !r) && (
        <p className="border-t border-line px-3 py-1.5 text-xs text-warn">
          {!f && `Ön: ${data.front.loads_error ?? data.front.error ?? 'yük yok'}. `}
          {!r && `Arka: ${data.rear.loads_error ?? data.rear.error ?? 'yük yok'}.`}
        </p>
      )}
    </div>
  );
}
