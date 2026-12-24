import { useEffect, useState } from 'react';

import { nf } from '../lib/format';
import { useStore } from '../lib/store';
import type { AxleCurves, Curves } from '../lib/types';
import { Badge, Card, CardHeader } from './ui';

export type Series = { name: string; color: string; dash?: boolean; y: (number | null)[] };

const FRONT = 'var(--color-accent, #2563eb)';
const REAR = '#d97706';

/** Basit çizgi grafiği: x ekseni ortak, birkaç seri. Eksenler sıfırı içerir. */
export function LineChart({
  title,
  x,
  xLabel,
  yLabel,
  series,
  zero = true,
}: {
  title: string;
  x: number[];
  xLabel: string;
  yLabel: string;
  series: Series[];
  /** false: y ekseni sıfırı içermek zorunda değil (ör. hareket oranı ~0,7 çevresinde). */
  zero?: boolean;
}) {
  const W = 270,
    H = 175,
    L = 50,
    R = 10,
    T = 10,
    B = 34;
  const ys = series.flatMap((s) => s.y.filter((v): v is number => v !== null && Number.isFinite(v)));
  if (ys.length === 0) return null;
  let y0 = zero ? Math.min(0, ...ys) : Math.min(...ys),
    y1 = zero ? Math.max(0, ...ys) : Math.max(...ys);
  if (y1 - y0 < (zero ? 1e-6 : 0.05)) {
    const m = (y0 + y1) / 2,
      h = zero ? 0.05 : 0.025;
    y0 = Math.min(y0, m - h);
    y1 = Math.max(y1, m + h);
  }
  const pad = (y1 - y0) * 0.08;
  y0 -= pad;
  y1 += pad;
  const x0 = Math.min(...x),
    x1 = Math.max(...x);
  const px = (v: number) => L + ((v - x0) / (x1 - x0)) * (W - L - R);
  const py = (v: number) => T + (1 - (v - y0) / (y1 - y0)) * (H - T - B);
  const ticks = (a: number, b: number, n = 4) => Array.from({ length: n + 1 }, (_, i) => a + ((b - a) * i) / n);
  const path = (y: (number | null)[]) => {
    let d = '';
    let pen = false;
    y.forEach((v, i) => {
      if (v === null || !Number.isFinite(v)) {
        pen = false;
        return;
      }
      d += `${pen ? 'L' : 'M'}${px(x[i]).toFixed(1)},${py(v).toFixed(1)}`;
      pen = true;
    });
    return d;
  };
  return (
    <figure className="min-w-0">
      <figcaption className="mb-1 text-xs font-medium text-fg-2">{title}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={title}>
        {ticks(y0, y1).map((v, i) => (
          <g key={`y${i}`}>
            <line x1={L} x2={W - R} y1={py(v)} y2={py(v)} stroke="currentColor" className="text-line" strokeWidth={0.5} />
            <text x={L - 4} y={py(v) + 3} textAnchor="end" className="fill-fg-3 text-[9px]">
              {nf(v, 2)}
            </text>
          </g>
        ))}
        {ticks(x0, x1).map((v, i) => (
          <text key={`x${i}`} x={px(v)} y={H - B + 12} textAnchor="middle" className="fill-fg-3 text-[9px]">
            {nf(v, 3)}
          </text>
        ))}
        <line x1={L} x2={W - R} y1={py(0)} y2={py(0)} stroke="currentColor" className="text-fg-3" strokeWidth={0.8} />
        {x0 < 0 && x1 > 0 && (
          <line x1={px(0)} x2={px(0)} y1={T} y2={H - B} stroke="currentColor" className="text-fg-3" strokeWidth={0.8} />
        )}
        {series.map((s) => (
          <path
            key={s.name}
            d={path(s.y)}
            fill="none"
            stroke={s.color}
            strokeWidth={1.8}
            strokeDasharray={s.dash ? '5 3' : undefined}
          />
        ))}
        <text x={(L + W - R) / 2} y={H - 4} textAnchor="middle" className="fill-fg-2 text-[10px]">
          {xLabel}
        </text>
        <text x={9} y={(T + H - B) / 2} textAnchor="middle" transform={`rotate(-90 9 ${(T + H - B) / 2})`} className="fill-fg-2 text-[10px]">
          {yLabel}
        </text>
      </svg>
      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-fg-2">
        {series.map((s) => (
          <span key={s.name} className="inline-flex items-center gap-1">
            <svg width="16" height="6">
              <line x1="0" x2="16" y1="3" y2="3" stroke={s.color} strokeWidth="2" strokeDasharray={s.dash ? '4 2' : undefined} />
            </svg>
            {s.name}
          </span>
        ))}
      </div>
    </figure>
  );
}

const ok = (a: AxleCurves) => !a.error && !!a.toe;

export default function CurvesCard() {
  const st = useStore();
  const [c, setC] = useState<Curves | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (!st.backend) return;
    let live = true;
    st.backend
      .curves(st.scenario)
      .then((x) => live && (setC(x), setErr(null)))
      .catch((e: Error) => live && setErr(e.message));
    return () => {
      live = false;
    };
  }, [st.backend, st.scenario, st.evaluation]);
  if (err) return null;
  if (!c) return null;
  const axles: [string, AxleCurves, string][] = [
    ['Ön', c.front, FRONT],
    ['Arka', c.rear, REAR],
  ];
  const avail = axles.filter(([, a]) => ok(a));
  const prov = axles.filter(([, a]) => ok(a) && a.provisional?.length).map(([n]) => n);
  const provMr = axles.filter(([, a]) => ok(a) && a.motion_ratio_provisional?.length).map(([n]) => n);
  const pick = (k: keyof AxleCurves, dash = false, suffix = '') =>
    avail.map(([n, a, col]) => ({ name: `${n}${suffix}`, color: col, dash, y: a[k] as (number | null)[] }));
  return (
    <Card>
      <CardHeader
        title="Kinematik eğrileri"
        sub="Sol köşe; tekerlek yolu + sıkışma. Yalpa eğrisinde kamber yere göre (+ üst dışa)."
        right={
          prov.length || provMr.length ? (
            <div className="flex flex-wrap justify-end gap-1.5">
              {prov.length > 0 && <Badge tone="fail">Geçici: {prov.join(', ')} yer tutucu sert noktalardan</Badge>}
              {provMr.length > 0 && <Badge tone="fail">Hareket oranı geçici: {provMr.join(', ')} yer tutucu rocker</Badge>}
            </div>
          ) : undefined
        }
      />
      <div className="grid gap-4 p-4 sm:grid-cols-2 xl:grid-cols-3">
        <LineChart title="Bump steer" x={c.bump_z_mm} xLabel="Tekerlek yolu [mm]" yLabel="Toe [°] (+ toe-out)" series={pick('toe')} />
        <LineChart title="Kamber – tekerlek yolu" x={c.bump_z_mm} xLabel="Tekerlek yolu [mm]" yLabel="Kamber [°]" series={pick('camber')} />
        <LineChart
          title="Yere göre kamber – gövde yalpası"
          x={c.roll_deg}
          xLabel="Yalpa açısı [°]"
          yLabel="Kamber [°]"
          series={[...pick('roll_outer_camber', false, ' dış'), ...pick('roll_inner_camber', true, ' iç')]}
        />
        {avail.some(([, a]) => a.motion_ratio) && (
          <LineChart
            title="Hareket oranı – tekerlek yolu (rocker)"
            x={c.bump_z_mm}
            xLabel="Tekerlek yolu [mm]"
            yLabel="MR (yay / teker)"
            zero={false}
            series={avail
              .filter(([, a]) => a.motion_ratio)
              .map(([n, a, col]) => ({ name: n, color: col, dash: false, y: a.motion_ratio as (number | null)[] }))}
          />
        )}
      </div>
      {axles
        .filter(([, a]) => a.error)
        .map(([n, a]) => (
          <div key={n} className="border-t border-line px-4 py-2 text-xs text-fg-3">
            {n} köşe çizilemedi: {a.error}
          </div>
        ))}
    </Card>
  );
}
