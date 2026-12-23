import { lazy, Suspense, useEffect, useMemo, useState } from 'react';

import { nf } from '../lib/format';
import { go } from '../lib/router';
import { useStore } from '../lib/store';
import type { Poses } from '../lib/types';
import type { PickedPoint } from './Hardpoints3D';
import { Badge, Button, Card, CardHeader } from './ui';

const Hardpoints3D = lazy(() => import('./Hardpoints3D'));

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
};

/** Radyan → derece, sayısal gürültü (< 1e-6°) sıfır gösterilir. */
const deg = (r: number) => {
  const d = (r * 180) / Math.PI;
  return nf(Math.abs(d) < 1e-6 ? 0 : d, 3);
};

/** Bekleyen sert nokta değişiklikleri → SI (m). Yalnız mm ya da m birimindeki vektörler önizlenir. */
function overridesFrom(pending: ReturnType<typeof useStore>['pending']): Record<string, number[]> {
  const out: Record<string, number[]> = {};
  for (const c of pending) {
    if (!c.id.startsWith('hardpoints.') || c.remove || !Array.isArray(c.value)) continue;
    const k = c.unit === 'mm' ? 1e-3 : c.unit === 'm' ? 1 : null;
    if (k !== null) out[c.id] = c.value.map((x) => x * k);
  }
  return out;
}

/** 3B sert nokta görünümü: tekerlek yolu kaydırıcısı, ayna, nokta seçimi, bekleyen değişiklik önizlemesi. */
export default function HardpointsCard() {
  const st = useStore();
  const overrides = useMemo(() => overridesFrom(st.pending), [st.pending]);
  const key = JSON.stringify(overrides);
  const [data, setData] = useState<Poses | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [idx, setIdx] = useState<number | null>(null);
  const [mirror, setMirror] = useState(true);
  const [picked, setPicked] = useState<PickedPoint | null>(null);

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
  const i = idx ?? data.z_mm.indexOf(0);
  const z = data.z_mm[i];
  const nOver = Object.keys(overrides).length;
  const prov = (['front', 'rear'] as const).filter((a) => data[a].provisional.length);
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
          <div className="flex flex-wrap justify-end gap-1.5">
            {nOver > 0 && <Badge tone="accent">{nOver} bekleyen değişiklik önizleniyor</Badge>}
            {prov.length > 0 && <Badge tone="fail">Geçici: {prov.map((a) => (a === 'front' ? 'ön' : 'arka')).join(', ')} yer tutucu</Badge>}
          </div>
        }
      />
      <div className="space-y-3 p-4">
        <Suspense fallback={<div className="h-[440px] rounded-lg bg-panel-2" />}>
          <Hardpoints3D
            data={data}
            poseIndex={i}
            showMirror={mirror}
            selected={picked ? `${picked.axle}:${picked.name}` : null}
            onPick={setPicked}
          />
        </Suspense>
        <div className="flex flex-wrap items-center gap-4 text-sm">
          <label className="flex min-w-64 flex-1 items-center gap-3">
            <span className="whitespace-nowrap text-fg-2">Tekerlek yolu</span>
            <input
              type="range"
              min={0}
              max={n - 1}
              value={i}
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
