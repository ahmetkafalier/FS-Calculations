/**
 * Mekanizma (K-023): parçalar, noktalar ve jointler; serbestlik analizi; sürücü süpürmesi.
 * Düzenlemeler taslaktır: her değişiklik sunucuda denetlenir (hiçbir şey kaydedilmez), "Kaydet" sebep ister.
 */
import { AlertTriangle, CheckCircle2, Plus, RotateCcw, Save, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { Bknz } from '../components/Bknz';
import { LineChart } from '../components/CurvesCard';
import { Badge, Button, Card, CardHeader, Dialog, Empty, Field, Input, Mono, Select } from '../components/ui';
import type { MechLoadsReq, MechSweepReq } from '../lib/api';
import { nf, SOURCE } from '../lib/format';
import type { Route } from '../lib/router';
import { go } from '../lib/router';
import { storage, useStore } from '../lib/store';
import type {
  JointType,
  MechCompliance,
  MechJoint,
  MechLoads,
  Mechanism,
  MechSweep,
  MechView,
  Source,
  Stiffness,
} from '../lib/types';

const AXLES = [
  ['front', 'Ön köşe'],
  ['rear', 'Arka köşe'],
] as const;
const AXIS_TYPES: JointType[] = ['revolute', 'universal', 'cylindrical', 'translational', 'fixed'];
const deg = (r: number | null | undefined) => (r == null ? null : (r * 180) / Math.PI);
const mm = (v: number) => v * 1e3;

function slug(s: string, taken: Set<string>): string {
  const base =
    s
      .toLocaleLowerCase('tr')
      .replace(/ı/g, 'i')
      .replace(/ğ/g, 'g')
      .replace(/ü/g, 'u')
      .replace(/ş/g, 's')
      .replace(/ö/g, 'o')
      .replace(/ç/g, 'c')
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_|_$/g, '') || 'x';
  let id = base;
  for (let k = 2; taken.has(id); k++) id = `${base}_${k}`;
  return id;
}

export default function MechanismPage({ route }: { route: Route }) {
  const st = useStore();
  const axle = (route.q.get('axle') === 'rear' ? 'rear' : 'front') as 'front' | 'rear';
  const live = st.backend?.mode === 'live';
  const [view, setView] = useState<MechView | null>(null);
  const [draft, setDraft] = useState<Mechanism | null>(null);
  const [check, setCheck] = useState<MechView | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState<null | 'save' | 'revert'>(null);

  const load = useCallback(async () => {
    if (!st.backend) return;
    setErr(null);
    try {
      const v = await st.backend.mechanism(axle, st.scenario);
      setView(v);
      setDraft(null);
      setCheck(null);
    } catch (e) {
      setErr((e as Error).message);
    }
  }, [st.backend, st.scenario, axle]);
  useEffect(() => {
    void load();
  }, [load, st.summary?.revision]);

  // taslak değişince sunucuda denetle (kaydetmez)
  const seq = useRef(0);
  useEffect(() => {
    if (!draft || !st.backend) return;
    const n = ++seq.current;
    const t = setTimeout(() => {
      st.backend!
        .mechanismCheck(axle, st.scenario, draft)
        .then((v) => n === seq.current && setCheck(v))
        .catch((e: Error) => n === seq.current && setErr(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [draft, st.backend, st.scenario, axle]);

  if (err && !view) return <Empty>{err}</Empty>;
  if (!view) return <Empty>Yükleniyor…</Empty>;
  const mech = draft ?? view.mechanism;
  const shown = draft ? (check ?? null) : view;
  const edit = (f: (m: Mechanism) => Mechanism) => setDraft(f(structuredClone(mech)));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex overflow-hidden rounded-md border border-line" role="group" aria-label="Aks">
          {AXLES.map(([id, label]) => (
            <button
              key={id}
              type="button"
              aria-pressed={axle === id}
              onClick={() => go('mechanism', { axle: id })}
              className={'px-3 py-1.5 text-sm ' + (axle === id ? 'bg-accent text-white' : 'hover:bg-panel-2')}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate font-medium">{mech.name}</div>
          <div className="text-xs text-fg-2">
            {view.stored ? 'Projede kayıtlı tanım' : 'Sert noktalardan şablon (kaydedilmedi)'}
            {draft && ' · kaydedilmemiş düzenleme var'}
          </div>
        </div>
        <Bknz id={`mech:${axle}`} />
        {draft && (
          <Button variant="ghost" onClick={() => (setDraft(null), setCheck(null))}>
            Düzenlemeyi bırak
          </Button>
        )}
        {live && view.stored && !draft && (
          <Button variant="outline" onClick={() => setSaving('revert')}>
            <RotateCcw className="size-4" /> Şablona dön
          </Button>
        )}
        {live && (draft || !view.stored) && (
          <Button variant="primary" disabled={!!draft && (!check || check.errors.length > 0)} onClick={() => setSaving('save')}>
            <Save className="size-4" /> Kaydet
          </Button>
        )}
      </div>
      {err && <div className="rounded-lg bg-fail-soft px-3 py-2 text-sm text-fail">{err}</div>}
      {!draft && (view.drift?.length ?? 0) > 0 && (
        <div className="rounded-lg bg-warn-soft px-3 py-2 text-sm text-warn" role="status">
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" />
            <div className="min-w-0 flex-1">
              <b className="font-medium">Kayıtlı tanım güncel şablondan farklı.</b> Bilinçli düzenleme olabilir; ama sert
              nokta ya da pushrod bağlantısı sonradan değiştiyse buradaki sonuçlar gereksinim kontrollerindeki yerleşik
              hesapla çelişir.
              <ul className="mt-1 list-disc pl-5 text-xs">
                {view.drift!.slice(0, 8).map((d) => (
                  <li key={d}>{d}</li>
                ))}
                {view.drift!.length > 8 && <li>… {view.drift!.length - 8} fark daha</li>}
              </ul>
            </div>
          </div>
        </div>
      )}

      <DofCard view={shown} pending={!!draft && !check} />

      <JointsCard mech={mech} view={view} editable={live} edit={edit} />
      <div className="grid gap-5 xl:grid-cols-2">
        <PartsCard mech={mech} editable={live} edit={edit} />
        <PointsCard mech={mech} view={shown ?? view} hardpoints={view.hardpoint_params} editable={live} edit={edit} />
      </div>
      <SweepCard mech={mech} axle={axle} draft={draft} blocked={!shown || shown.errors.length > 0} />
      <LoadsCard mech={mech} axle={axle} draft={draft} blocked={!shown || shown.errors.length > 0} />
      <ComplianceCard
        mech={mech}
        axle={axle}
        draft={draft}
        editable={live}
        edit={edit}
        setDraft={setDraft}
        blocked={!shown || shown.errors.length > 0}
      />

      {saving && (
        <SaveDialog
          mode={saving}
          onClose={() => setSaving(null)}
          onSave={async (reason, author) => {
            const r = await st.backend!.mechanismSave(
              axle,
              saving === 'revert' ? null : mech,
              reason,
              author,
              st.summary?.revision,
            );
            setSaving(null);
            await st.reload();
            setView(r.view);
            setDraft(null);
            setCheck(null);
          }}
        />
      )}
    </div>
  );
}

function DofCard({ view, pending }: { view: MechView | null; pending: boolean }) {
  const a = view?.analysis;
  const ok = a && view.errors.length === 0 && a.dof === a.drivers && a.redundant === 0;
  return (
    <Card>
      <CardHeader
        title="Serbestlik analizi"
        sub="Grübler sayımı yalnız denklem sayar; gerçek serbestlik kısıt Jacobian'ının rankından (statik konumda)."
        right={
          pending ? (
            <Badge>denetleniyor…</Badge>
          ) : ok ? (
            <Badge tone="pass">
              <CheckCircle2 className="mr-1 inline size-3.5" />
              Tutarlı
            </Badge>
          ) : (
            <Badge tone="warn">
              <AlertTriangle className="mr-1 inline size-3.5" />
              Kontrol et
            </Badge>
          )
        }
      />
      <div className="space-y-3 p-4">
        {view?.errors.length ? (
          <ul className="space-y-1 text-sm text-fail">
            {view.errors.map((e) => (
              <li key={e}>• {e}</li>
            ))}
          </ul>
        ) : null}
        {a && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {(
              [
                ['Hareketli parça', a.bodies],
                ['Kısıt denklemi', a.equations],
                ['Grübler (6n − Σ)', a.gruebler],
                ['Gerçek serbestlik', a.dof],
                ['Gereksiz kısıt', a.redundant],
                ['Sürücü', a.drivers],
              ] as const
            ).map(([k, v]) => (
              <div key={k} className="rounded-lg bg-panel-2 px-3 py-2">
                <div className="text-xs text-fg-2">{k}</div>
                <div className="num text-lg font-medium">{v}</div>
              </div>
            ))}
          </div>
        )}
        {a?.messages.map((m) => (
          <p key={m} className="text-sm text-warn">
            {m}
          </p>
        ))}
      </div>
    </Card>
  );
}

function PointSelect({
  mech,
  value,
  onChange,
  label,
}: {
  mech: Mechanism;
  value: string | null | undefined;
  onChange: (v: string) => void;
  label: string;
}) {
  return (
    <Select value={value ?? ''} onChange={(e) => onChange(e.target.value)} aria-label={label} className="w-44">
      {!value && <option value="">—</option>}
      {mech.points.map((p) => (
        <option key={p.id} value={p.id}>
          {p.name}
        </option>
      ))}
    </Select>
  );
}

function JointsCard({
  mech,
  view,
  editable,
  edit,
}: {
  mech: Mechanism;
  view: MechView;
  editable: boolean;
  edit: (f: (m: Mechanism) => Mechanism) => void;
}) {
  const types = view.joint_types;
  const set = (id: string, patch: Partial<MechJoint>) =>
    edit((m) => ({ ...m, joints: m.joints.map((j) => (j.id === id ? normalize({ ...j, ...patch }) : j)) }));
  const normalize = (j: MechJoint): MechJoint => {
    const out = { ...j };
    if (out.type !== 'link') out.point_j = null;
    else out.point_j = out.point_j ?? out.point;
    if (!AXIS_TYPES.includes(out.type)) out.axis = null;
    else out.axis = out.axis ?? [out.point, mech.points.find((p) => p.id !== out.point)?.id ?? out.point];
    if (out.type !== 'universal') out.axis_j = null;
    else out.axis_j = out.axis_j ?? out.axis;
    return out;
  };
  const partName = (id: string) => mech.parts.find((p) => p.id === id)?.name ?? id;
  return (
    <Card>
      <CardHeader
        title="Jointler"
        sub="i parçası j parçasına bağlanır. Eksen iki noktayla (ilkinden ikincisine). Bağlantı çubuğu: iki uçta küresel, sabit boy (1 denklem)."
        right={
          editable ? (
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                edit((m) => {
                  const ids = new Set(m.joints.map((j) => j.id));
                  const pi = m.parts.find((p) => !p.ground)?.id ?? m.parts[0].id;
                  const pj = m.parts.find((p) => p.ground)?.id ?? m.parts[0].id;
                  return {
                    ...m,
                    joints: [
                      ...m.joints,
                      {
                        id: slug('joint', ids),
                        name: 'Yeni joint',
                        type: 'spherical',
                        part_i: pi,
                        part_j: pj,
                        point: m.points[0].id,
                      },
                    ],
                  };
                })
              }
            >
              <Plus className="size-4" /> Joint ekle
            </Button>
          ) : undefined
        }
      />
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-panel-2 text-left text-xs text-fg-2">
            <tr>
              {['Ad', 'Tip', 'i parçası', 'j parçası', 'Nokta', 'j noktası / eksen', ''].map((h) => (
                <th key={h} className="px-3 py-2 font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {mech.joints.map((j) => (
              <tr key={j.id} className="border-t border-line align-top">
                <td className="px-3 py-2">
                  {editable ? (
                    <Input className="w-40" value={j.name} onChange={(e) => set(j.id, { name: e.target.value })} aria-label="Joint adı" />
                  ) : (
                    j.name
                  )}
                  <Mono className="mt-1 block text-[11px]">{j.id}</Mono>
                </td>
                <td className="px-3 py-2">
                  {editable ? (
                    <Select
                      value={j.type}
                      onChange={(e) => set(j.id, { type: e.target.value as JointType })}
                      aria-label={`${j.name} tipi`}
                      className="w-40"
                    >
                      {types.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name} ({t.equations})
                        </option>
                      ))}
                    </Select>
                  ) : (
                    types.find((t) => t.id === j.type)?.name
                  )}
                </td>
                {(['part_i', 'part_j'] as const).map((k) => (
                  <td key={k} className="px-3 py-2">
                    {editable ? (
                      <Select className="w-36" value={j[k]} onChange={(e) => set(j.id, { [k]: e.target.value })} aria-label={k}>
                        {mech.parts.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name}
                          </option>
                        ))}
                      </Select>
                    ) : (
                      partName(j[k])
                    )}
                  </td>
                ))}
                <td className="px-3 py-2">
                  {editable ? (
                    <PointSelect mech={mech} value={j.point} label="Nokta" onChange={(v) => set(j.id, { point: v })} />
                  ) : (
                    mech.points.find((p) => p.id === j.point)?.name
                  )}
                </td>
                <td className="space-y-1 px-3 py-2">
                  {j.type === 'link' &&
                    (editable ? (
                      <PointSelect mech={mech} value={j.point_j} label="j noktası" onChange={(v) => set(j.id, { point_j: v })} />
                    ) : (
                      mech.points.find((p) => p.id === j.point_j)?.name
                    ))}
                  {j.axis && (
                    <div className="flex items-center gap-1">
                      <span className="w-12 text-xs text-fg-2">eksen</span>
                      {editable ? (
                        <>
                          <PointSelect mech={mech} value={j.axis[0]} label="eksen başı" onChange={(v) => set(j.id, { axis: [v, j.axis![1]] })} />
                          <span>→</span>
                          <PointSelect mech={mech} value={j.axis[1]} label="eksen sonu" onChange={(v) => set(j.id, { axis: [j.axis![0], v] })} />
                        </>
                      ) : (
                        <span>
                          {j.axis.map((a) => mech.points.find((p) => p.id === a)?.name).join(' → ')}
                        </span>
                      )}
                    </div>
                  )}
                  {j.axis_j && (
                    <div className="flex items-center gap-1">
                      <span className="w-12 text-xs text-fg-2">j ekseni</span>
                      {editable ? (
                        <>
                          <PointSelect mech={mech} value={j.axis_j[0]} label="j ekseni başı" onChange={(v) => set(j.id, { axis_j: [v, j.axis_j![1]] })} />
                          <span>→</span>
                          <PointSelect mech={mech} value={j.axis_j[1]} label="j ekseni sonu" onChange={(v) => set(j.id, { axis_j: [j.axis_j![0], v] })} />
                        </>
                      ) : (
                        <span>{j.axis_j.map((a) => mech.points.find((p) => p.id === a)?.name).join(' → ')}</span>
                      )}
                    </div>
                  )}
                </td>
                <td className="px-3 py-2 text-right">
                  {editable && (
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={`${j.name} sil`}
                      onClick={() => edit((m) => ({ ...m, joints: m.joints.filter((x) => x.id !== j.id) }))}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function PartsCard({
  mech,
  editable,
  edit,
}: {
  mech: Mechanism;
  editable: boolean;
  edit: (f: (m: Mechanism) => Mechanism) => void;
}) {
  const [name, setName] = useState('');
  const used = (id: string) =>
    mech.joints.some((j) => j.part_i === id || j.part_j === id) ||
    mech.measures.some((m) => m.part_i === id || m.part_j === id) ||
    mech.drivers.some((d) => d.part === id) ||
    mech.wheel?.part === id;
  return (
    <Card>
      <CardHeader title="Parçalar" sub="Rijit gövdeler; şasi sabittir. Kullanılan parça silinemez." />
      <ul className="divide-y divide-line">
        {mech.parts.map((p) => (
          <li key={p.id} className="flex items-center gap-3 px-4 py-2 text-sm">
            {editable ? (
              <Input
                value={p.name}
                aria-label="Parça adı"
                onChange={(e) =>
                  edit((m) => ({ ...m, parts: m.parts.map((x) => (x.id === p.id ? { ...x, name: e.target.value } : x)) }))
                }
              />
            ) : (
              <span className="flex-1">{p.name}</span>
            )}
            <Mono className="text-[11px]">{p.id}</Mono>
            {p.ground && <Badge>şasi</Badge>}
            {editable && !p.ground && (
              <Button
                size="sm"
                variant="ghost"
                disabled={used(p.id)}
                title={used(p.id) ? 'Önce bu parçayı kullanan jointleri değiştir' : undefined}
                aria-label={`${p.name} sil`}
                onClick={() => edit((m) => ({ ...m, parts: m.parts.filter((x) => x.id !== p.id) }))}
              >
                <Trash2 className="size-4" />
              </Button>
            )}
          </li>
        ))}
      </ul>
      {editable && (
        <div className="flex gap-2 border-t border-line p-3">
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Yeni parça adı (ör. ARB kolu)" />
          <Button
            variant="outline"
            disabled={!name.trim()}
            onClick={() => {
              edit((m) => ({
                ...m,
                parts: [...m.parts, { id: slug(name, new Set(m.parts.map((x) => x.id))), name: name.trim(), ground: false }],
              }));
              setName('');
            }}
          >
            <Plus className="size-4" /> Ekle
          </Button>
        </div>
      )}
    </Card>
  );
}

function PointsCard({
  mech,
  view,
  hardpoints,
  editable,
  edit,
}: {
  mech: Mechanism;
  view: MechView;
  hardpoints: string[];
  editable: boolean;
  edit: (f: (m: Mechanism) => Mechanism) => void;
}) {
  const st = useStore();
  const [add, setAdd] = useState('');
  const usedParams = new Set(mech.points.map((p) => p.param).filter(Boolean));
  const free = hardpoints.filter((h) => !usedParams.has(h));
  const pname = (pid: string) => st.params.find((p) => p.id === pid)?.name ?? pid;
  return (
    <Card>
      <CardHeader title="Noktalar" sub="Sert noktaya bağlı noktalar parametre değişince kendiliğinden güncellenir." />
      <div className="max-h-[420px] overflow-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-panel-2 text-left text-xs text-fg-2">
            <tr>
              <th className="px-3 py-2 font-medium">Nokta</th>
              <th className="px-3 py-2 font-medium">Kaynak</th>
              <th className="px-3 py-2 text-right font-medium">x; y; z [mm]</th>
            </tr>
          </thead>
          <tbody>
            {mech.points.map((p) => {
              const info = view.point_info[p.id];
              const c = view.coords[p.id];
              return (
                <tr key={p.id} className="border-t border-line">
                  <td className="px-3 py-1.5">
                    {p.name}
                    <Mono className="block text-[11px]">{p.id}</Mono>
                  </td>
                  <td className="px-3 py-1.5 text-xs">
                    {p.param ? (
                      <button type="button" className="text-left text-accent hover:underline" onClick={() => go('parameters', { id: p.param! })}>
                        {pname(p.param)}
                      </button>
                    ) : p.wheel ? (
                      'Türetilmiş: teker (kamber, iz, yüklü yarıçap)'
                    ) : p.offset_from ? (
                      `Türetilmiş: ${p.offset_from} + (${p.offset!.map((x) => nf(mm(x), 3)).join('; ')}) mm`
                    ) : (
                      'Sabit koordinat'
                    )}
                    {info?.missing && <Badge tone="fail" className="ml-1">girilmedi</Badge>}
                    {info?.provisional && <Badge tone="fail" className="ml-1">yer tutucu</Badge>}
                  </td>
                  <td className="num px-3 py-1.5 text-right text-fg-2">{c ? c.map((x) => nf(mm(x), 5)).join('; ') : '—'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {editable && (
        <div className="flex gap-2 border-t border-line p-3">
          <Select value={add} onChange={(e) => setAdd(e.target.value)} aria-label="Eklenecek sert nokta" className="min-w-0 flex-1">
            <option value="">Sert nokta ekle…</option>
            {free.map((h) => (
              <option key={h} value={h}>
                {pname(h)}
              </option>
            ))}
          </Select>
          <Button
            variant="outline"
            disabled={!add}
            onClick={() => {
              edit((m) => ({
                ...m,
                points: [
                  ...m.points,
                  { id: slug(add.replace(/^hardpoints\./, ''), new Set(m.points.map((x) => x.id))), name: pname(add), param: add },
                ],
              }));
              setAdd('');
            }}
          >
            <Plus className="size-4" /> Ekle
          </Button>
        </div>
      )}
    </Card>
  );
}

function SweepCard({
  mech,
  axle,
  draft,
  blocked,
}: {
  mech: Mechanism;
  axle: string;
  draft: Mechanism | null;
  blocked: boolean;
}) {
  const st = useStore();
  const [driver, setDriver] = useState(mech.drivers[0]?.id ?? '');
  const d = mech.drivers.find((x) => x.id === driver) ?? mech.drivers[0];
  const [range, setRange] = useState<{ start: string; stop: string; step: string } | null>(null);
  const [res, setRes] = useState<MechSweep | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const r = range ?? (d ? { start: nf(mm(d.start), 4), stop: nf(mm(d.stop), 4), step: nf(mm(d.step), 4) } : null);
  const num = (s: string) => Number(s.replace(',', '.')) / 1e3;
  const run = useCallback(async () => {
    if (!st.backend || !d || !r) return;
    setBusy(true);
    setErr(null);
    try {
      const req: MechSweepReq = { driver: d.id, start: num(r.start), stop: num(r.stop), step: num(r.step), mechanism: draft };
      setRes(await st.backend.mechanismSweep(axle, st.scenario, req));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, [st.backend, st.scenario, axle, d, r, draft]);
  // açılışta varsayılan süpürme
  const first = useRef(true);
  useEffect(() => {
    if (first.current && !blocked && d) {
      first.current = false;
      void run();
    }
  }, [blocked, d, run]);
  const charts = useMemo(() => {
    if (!res) return null;
    const x = res.values.map((v) => mm(v));
    const P = res.poses;
    const wheel = P.some((p) => p?.wheel);
    const dist = mech.measures.filter((m) => m.kind === 'distance');
    return { x, P, wheel, dist };
  }, [res, mech.measures]);
  if (!d) return null;
  const xLabel = `${d.name} [mm]`;
  return (
    <Card>
      <CardHeader
        title="Analiz: sürücü süpürmesi"
        sub="Seçilen sürücü aralık boyunca değişir, diğer sürücüler sıfırda. Oran = −d(ölçüm)/d(sürücü) (yay-damper için hareket oranı)."
        right={
          res?.reference ? (
            <Badge tone={Math.max(...Object.values(res.reference.max_diff).map((v) => v ?? 0)) < 1e-8 ? 'pass' : 'warn'}>
              Yerleşik çözücüden fark: toe {nf(deg(res.reference.max_diff.toe) ?? 0, 2)}°, kamber{' '}
              {nf(deg(res.reference.max_diff.camber) ?? 0, 2)}°
            </Badge>
          ) : undefined
        }
      />
      <div className="space-y-4 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Sürücü">
            <Select
              value={d.id}
              onChange={(e) => {
                setDriver(e.target.value);
                setRange(null);
              }}
            >
              {mech.drivers.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.name}
                </option>
              ))}
            </Select>
          </Field>
          {r &&
            (['start', 'stop', 'step'] as const).map((k) => (
              <Field key={k} label={{ start: 'Başlangıç [mm]', stop: 'Bitiş [mm]', step: 'Adım [mm]' }[k]}>
                <Input className="w-28" value={r[k]} onChange={(e) => setRange({ ...r, [k]: e.target.value })} />
              </Field>
            ))}
          <Button variant="primary" disabled={busy || blocked} onClick={() => void run()}>
            {busy ? 'Çözülüyor…' : 'Çöz'}
          </Button>
        </div>
        {blocked && <p className="text-sm text-warn">Önce tanımdaki hataları düzelt.</p>}
        {err && <p className="text-sm text-fail">{err}</p>}
        {res && res.poses.some((p) => p === null) && (
          <p className="text-sm text-warn">
            Bazı konumlarda mekanizma kapanmadı (boş kalan noktalar): aralık geometrinin sınırını aşıyor olabilir.
          </p>
        )}
        {charts && (
          <div className="grid gap-4 lg:grid-cols-2">
            {charts.wheel && (
              <>
                <LineChart
                  title="Toe"
                  x={charts.x}
                  xLabel={xLabel}
                  yLabel="Toe [°] (+ toe-out)"
                  series={[
                    { name: 'Joint çözücü', color: 'var(--color-accent, #2563eb)', y: charts.P.map((p) => deg(p?.wheel?.toe)) },
                    ...(res?.reference
                      ? [{ name: 'Yerleşik', color: '#d97706', dash: true, y: res.reference.toe.map((v) => deg(v)) }]
                      : []),
                  ]}
                />
                <LineChart
                  title="Kamber"
                  x={charts.x}
                  xLabel={xLabel}
                  yLabel="Kamber [°] (+ üst dışa)"
                  series={[
                    { name: 'Joint çözücü', color: 'var(--color-accent, #2563eb)', y: charts.P.map((p) => deg(p?.wheel?.camber)) },
                    ...(res?.reference
                      ? [{ name: 'Yerleşik', color: '#d97706', dash: true, y: res.reference.camber.map((v) => deg(v)) }]
                      : []),
                  ]}
                />
              </>
            )}
            {charts.dist.map((m) => (
              <LineChart
                key={m.id}
                title={`${m.name}: oran`}
                x={charts.x}
                xLabel={xLabel}
                yLabel="−d(ölçüm)/d(sürücü)"
                zero={false}
                series={[{ name: m.name, color: '#7c3aed', y: charts.P.map((p) => p?.rates[m.id] ?? null) }]}
              />
            ))}
            {charts.dist.map((m) => (
              <LineChart
                key={`${m.id}-len`}
                title={m.name}
                x={charts.x}
                xLabel={xLabel}
                yLabel="[mm]"
                zero={false}
                series={[
                  {
                    name: m.name,
                    color: '#ca8a04',
                    y: charts.P.map((p) => {
                      const v = p?.measures[m.id];
                      return typeof v === 'number' ? mm(v) : null;
                    }),
                  },
                ]}
              />
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}

const CASES: { id: MechLoadsReq['case']; name: string }[] = [
  { id: 'cornering', name: 'Viraj' },
  { id: 'braking', name: 'Fren' },
  { id: 'bump', name: 'Tümsek' },
  { id: 'custom', name: 'Özel' },
];

function Axial({ v }: { v: number }) {
  if (Math.abs(v) < 1e-3) return <span className="text-fg-3">0</span>;
  return (
    <span className={v > 0 ? 'text-[#dc2626]' : 'text-[#2563eb]'}>
      {v > 0 ? '+' : ''}
      {nf(v, 4)}
    </span>
  );
}

/** Quasi-static yükler (K-024): temas noktasına kuvvet; joint reaksiyonları, bağlantı çubuğu ve yay kuvvetleri. */
function LoadsCard({
  mech,
  axle,
  draft,
  blocked,
}: {
  mech: Mechanism;
  axle: string;
  draft: Mechanism | null;
  blocked: boolean;
}) {
  const st = useStore();
  const [kase, setKase] = useState<MechLoadsReq['case']>('bump');
  const [F, setF] = useState(['0', '0', '1000']);
  const [res, setRes] = useState<MechLoads | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = useCallback(
    async (c: MechLoadsReq['case']) => {
      if (!st.backend) return;
      setBusy(true);
      setErr(null);
      try {
        const req: MechLoadsReq = { case: c, mechanism: draft };
        if (c === 'custom') req.force = F.map((x) => Number(x.replace(',', '.')));
        setRes(await st.backend.mechanismLoads(axle, st.scenario, req));
      } catch (e) {
        setRes(null);
        setErr((e as Error).message);
      } finally {
        setBusy(false);
      }
    },
    [st.backend, st.scenario, axle, draft, F],
  );
  const first = useRef(true);
  useEffect(() => {
    if (first.current && !blocked) {
      first.current = false;
      void run('bump');
    }
  }, [blocked, run]);
  const partName = (id: string) => mech.parts.find((p) => p.id === id)?.name ?? id;
  return (
    <Card>
      <CardHeader
        title="Yükler: joint reaksiyonları"
        sub="Kuvvet teker temas noktasına, statik konumda uygulanır. Tekerlek yolunu yay elemanları taşır (o boyda rijit), kremayer yerinde tutulur. Kuvvet: j parçasının i parçasına uyguladığı; moment joint noktasında."
        right={
          res?.reference ? (
            <Badge
              tone={res.reference.every((r) => r.diff == null || Math.abs(r.diff) < 1e-3) ? 'pass' : 'warn'}
            >
              Yerleşik bağlantı yükleriyle{' '}
              {res.reference.every((r) => r.diff == null || Math.abs(r.diff) < 1e-3) ? 'aynı' : 'farklı'}
            </Badge>
          ) : undefined
        }
      />
      <div className="space-y-4 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex overflow-hidden rounded-md border border-line" role="group" aria-label="Yük durumu">
            {CASES.map((c) => (
              <button
                key={c.id}
                type="button"
                aria-pressed={kase === c.id}
                onClick={() => {
                  setKase(c.id);
                  if (c.id !== 'custom') void run(c.id);
                }}
                className={'px-3 py-1.5 text-sm ' + (kase === c.id ? 'bg-accent text-white' : 'hover:bg-panel-2')}
              >
                {c.name}
              </button>
            ))}
          </div>
          {kase === 'custom' && (
            <>
              {(['Fx', 'Fy', 'Fz'] as const).map((n, k) => (
                <Field key={n} label={`${n} [N]`}>
                  <Input
                    className="w-24"
                    value={F[k]}
                    onChange={(e) => setF(F.map((x, q) => (q === k ? e.target.value : x)))}
                  />
                </Field>
              ))}
              <Button variant="primary" disabled={busy || blocked} onClick={() => void run('custom')}>
                Çöz
              </Button>
            </>
          )}
        </div>
        {blocked && <p className="text-sm text-warn">Önce tanımdaki hataları düzelt.</p>}
        {err && <p className="text-sm text-fail">{err}</p>}
        {res && (
          <>
            <p className="text-sm text-fg-2">
              {res.case_name}: temas kuvveti{' '}
              <span className="num">({res.contact_force.map((v) => nf(v, 4)).join('; ')}) N</span> · x ileri, y sola, z
              yukarı
            </p>
            {res.messages.map((m) => (
              <p key={m} className="text-sm text-warn">
                {m}
              </p>
            ))}
            <div className="overflow-x-auto rounded-lg border border-line">
              <table className="w-full text-sm">
                <caption className="px-3 py-2 text-left text-xs text-fg-2">
                  Jointler (kuvvet N, moment N·m; eksenel + çekme, − basma)
                </caption>
                <thead className="bg-panel-2 text-xs text-fg-2">
                  <tr>
                    <th className="px-3 py-1.5 text-left font-medium">Joint</th>
                    <th className="px-3 py-1.5 text-left font-medium">j → i</th>
                    <th className="px-3 py-1.5 text-right font-medium">Fx; Fy; Fz</th>
                    <th className="px-3 py-1.5 text-right font-medium">|F|</th>
                    <th className="px-3 py-1.5 text-right font-medium">Eksenel</th>
                    <th className="px-3 py-1.5 text-right font-medium">|M|</th>
                  </tr>
                </thead>
                <tbody className="num">
                  {res.joints.map((j) => {
                    const M = Math.hypot(...j.moment);
                    return (
                      <tr key={j.id} className="border-t border-line">
                        <td className="px-3 py-1.5">{j.name}</td>
                        <td className="px-3 py-1.5 text-xs text-fg-2">
                          {partName(j.part_j)} → {partName(j.part_i)}
                        </td>
                        <td className="px-3 py-1.5 text-right text-fg-2">{j.force.map((v) => nf(v, 4)).join('; ')}</td>
                        <td className="px-3 py-1.5 text-right">{nf(j.force_magnitude, 4)}</td>
                        <td className="px-3 py-1.5 text-right">{j.axial != null ? <Axial v={j.axial} /> : '—'}</td>
                        <td className="px-3 py-1.5 text-right">{M < 1e-6 ? <span className="text-fg-3">0</span> : nf(M, 4)}</td>
                      </tr>
                    );
                  })}
                  {res.springs.map((x) => (
                    <tr key={x.id} className="border-t border-line bg-panel-2/40">
                      <td className="px-3 py-1.5">{x.name}</td>
                      <td className="px-3 py-1.5 text-xs text-fg-2">yay elemanı</td>
                      <td className="px-3 py-1.5" />
                      <td className="px-3 py-1.5 text-right">{nf(Math.abs(x.axial), 4)}</td>
                      <td className="px-3 py-1.5 text-right">
                        <Axial v={x.axial} />
                      </td>
                      <td className="px-3 py-1.5" />
                    </tr>
                  ))}
                  {res.drivers.map((x) => (
                    <tr key={x.id} className="border-t border-line bg-panel-2/40">
                      <td className="px-3 py-1.5">{x.name}</td>
                      <td className="px-3 py-1.5 text-xs text-fg-2">tutulan sürücü</td>
                      <td className="px-3 py-1.5" />
                      <td className="px-3 py-1.5 text-right">{nf(Math.abs(x.force), 4)}</td>
                      <td className="px-3 py-1.5 text-right">
                        <Axial v={x.force} />
                      </td>
                      <td className="px-3 py-1.5" />
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {res.reference && (
              <div className="overflow-x-auto rounded-lg border border-line">
                <table className="w-full text-sm">
                  <caption className="px-3 py-2 text-left text-xs text-fg-2">
                    Yerleşik bağlantı yükü çözümüyle karşılaştırma (N)
                  </caption>
                  <thead className="bg-panel-2 text-xs text-fg-2">
                    <tr>
                      <th className="px-3 py-1.5 text-left font-medium">Büyüklük</th>
                      <th className="px-3 py-1.5 text-right font-medium">Joint çözücü</th>
                      <th className="px-3 py-1.5 text-right font-medium">Yerleşik</th>
                      <th className="px-3 py-1.5 text-right font-medium">Fark</th>
                    </tr>
                  </thead>
                  <tbody className="num">
                    {res.reference.map((r) => (
                      <tr key={r.name} className="border-t border-line">
                        <td className="px-3 py-1.5">{r.name}</td>
                        <td className="px-3 py-1.5 text-right">{r.mechanism == null ? '—' : nf(r.mechanism, 5)}</td>
                        <td className="px-3 py-1.5 text-right">{r.builtin == null ? '—' : nf(r.builtin, 5)}</td>
                        <td className="px-3 py-1.5 text-right">{r.diff == null ? '—' : nf(r.diff, 2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>
    </Card>
  );
}

/** Sertlik alanları: SI ↔ gösterim (N/mm, N·m/°). */
const SFIELDS = [
  { k: 'radial', label: 'Radyal', unit: 'N/mm', f: 1e-3 },
  { k: 'axial', label: 'Eksenel', unit: 'N/mm', f: 1e-3 },
  { k: 'conical', label: 'Konik', unit: 'N·m/°', f: Math.PI / 180 },
  { k: 'torsional', label: 'Burulma', unit: 'N·m/°', f: Math.PI / 180 },
] as const;
type SKey = (typeof SFIELDS)[number]['k'];

/** Hangi sertlik bileşenleri bu elemana uygulanır. */
function allowed(type: string): SKey[] {
  if (type === 'link' || type === 'spring') return ['axial'];
  if (type === 'spherical') return ['radial'];
  return ['radial', 'axial', 'conical', 'torsional'];
}

function StiffInput({ v, f, onChange, label }: { v: number | null | undefined; f: number; onChange: (x: number | null) => void; label: string }) {
  const show = (x: number | null | undefined) => (x == null ? '' : String(Number((x * f).toPrecision(4))).replace('.', ','));
  const [txt, setTxt] = useState(show(v));
  useEffect(() => setTxt(show(v)), [v, f]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Input
      className="w-24 text-right"
      aria-label={label}
      value={txt}
      placeholder="—"
      onChange={(e) => setTxt(e.target.value)}
      onBlur={() => {
        const t = txt.trim().replace(',', '.');
        if (!t) return onChange(null);
        const n = Number(t);
        if (Number.isFinite(n) && n > 0) onChange(n / f);
        else setTxt(show(v));
      }}
    />
  );
}

/** Esneklik (K-025): sertlikler ve yük altında toe/kamber değişimi. Teker merkezi yüksekliği ve kremayer tutulur. */
function ComplianceCard({
  mech,
  axle,
  draft,
  editable,
  edit,
  setDraft,
  blocked,
}: {
  mech: Mechanism;
  axle: string;
  draft: Mechanism | null;
  editable: boolean;
  edit: (f: (m: Mechanism) => Mechanism) => void;
  setDraft: (m: Mechanism) => void;
  blocked: boolean;
}) {
  const st = useStore();
  const [kase, setKase] = useState<MechLoadsReq['case']>('cornering');
  const [F, setF] = useState(['0', '-1000', '0']);
  const [res, setRes] = useState<MechCompliance | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const preview = st.backend?.mode !== 'live';
  const hasStiff =
    mech.joints.some((j) => j.stiffness) || (mech.springs ?? []).some((s) => s.stiffness);
  const run = useCallback(
    async (c: MechLoadsReq['case']) => {
      if (!st.backend) return;
      setBusy(true);
      setErr(null);
      try {
        const req: MechLoadsReq = { case: c, mechanism: draft };
        if (c === 'custom') req.force = F.map((x) => Number(x.replace(',', '.')));
        setRes(await st.backend.mechanismCompliance(axle, st.scenario, req));
      } catch (e) {
        setRes(null);
        setErr((e as Error).message);
      } finally {
        setBusy(false);
      }
    },
    [st.backend, st.scenario, axle, draft, F],
  );
  // önizlemede hazır sonuç; canlıda sertlik varsa açılışta viraj
  const first = useRef(true);
  useEffect(() => {
    if (first.current && !blocked && (hasStiff || preview)) {
      first.current = false;
      void run('cornering');
    }
  }, [blocked, hasStiff, preview, run]);
  const rows: { id: string; name: string; type: string; kind: 'joint' | 'spring'; s: Stiffness | null | undefined }[] = [
    ...mech.joints.filter((j) => j.type !== 'translational').map((j) => ({ id: j.id, name: j.name, type: j.type, kind: 'joint' as const, s: j.stiffness })),
    ...(mech.springs ?? []).map((x) => ({ id: x.id, name: x.name, type: 'spring', kind: 'spring' as const, s: x.stiffness })),
  ];
  const shownRows = preview && !hasStiff && res ? res.stiffness.map((x) => ({ id: x.id, name: x.name, type: x.type, kind: x.kind, s: x as Stiffness })) : rows;
  const setS = (id: string, kind: 'joint' | 'spring', patch: Partial<Stiffness> | null) =>
    edit((m) => {
      const upd = (cur: Stiffness | null | undefined): Stiffness | null => {
        if (patch === null) return null;
        const next = { source: 'estimated' as Source, note: '', ...(cur ?? {}), ...patch };
        // elle girilen değer hesaplanan kaynağa bağlı kalmasın
        if ('axial' in patch || (patch.source && patch.source !== 'calculated')) next.axial_ref = null;
        return SFIELDS.some((f) => next[f.k] != null) ? next : null;
      };
      return kind === 'joint'
        ? { ...m, joints: m.joints.map((j) => (j.id === id ? { ...j, stiffness: upd(j.stiffness) } : j)) }
        : { ...m, springs: (m.springs ?? []).map((x) => (x.id === id ? { ...x, stiffness: upd(x.stiffness) } : x)) };
    });
  const w = res?.wheel_delta;
  const Fmag = res ? Math.hypot(...res.contact_force) / 1000 : 0;
  return (
    <Card>
      <CardHeader
        title="Esneklik (compliance)"
        sub="Teker merkezi yüksekliği ve kremayer tutulur (kriko). Sertliği girilmiş jointler, çubuklar ve yaylar esner; boş alan: joint rijit, yay serbest. Sonuç, uygulanan yüke karşı ek esnemedir."
        right={
          <div className="flex items-center gap-2">
            {(res?.placeholder || rows.some((r) => r.s?.source === 'placeholder')) && <Badge tone="fail">Yer tutucu sertlik</Badge>}
            {editable && (
              <Button
                size="sm"
                variant="outline"
                onClick={async () => {
                  try {
                    setDraft(await st.backend!.mechanismStiffnessPlaceholders(axle, st.scenario, draft ?? mech));
                  } catch (e) {
                    setErr((e as Error).message);
                  }
                }}
              >
                Yer tutucu sertlik ekle
              </Button>
            )}
          </div>
        }
      />
      <div className="space-y-4 p-4">
        <div className="overflow-x-auto rounded-lg border border-line">
          <table className="w-full text-sm">
            <caption className="px-3 py-2 text-left text-xs text-fg-2">
              Sertlikler {preview && !hasStiff ? '(önizleme: yer tutucu sertlikli taslak)' : ''}
            </caption>
            <thead className="bg-panel-2 text-xs text-fg-2">
              <tr>
                <th className="px-3 py-1.5 text-left font-medium">Eleman</th>
                {SFIELDS.map((f) => (
                  <th key={f.k} className="px-3 py-1.5 text-right font-medium">
                    {f.label} [{f.unit}]
                  </th>
                ))}
                <th className="px-3 py-1.5 text-left font-medium">Kaynak</th>
              </tr>
            </thead>
            <tbody className="num">
              {shownRows.map((r) => (
                <tr key={r.id} className="border-t border-line">
                  <td className="px-3 py-1.5">
                    {r.name}
                    <span className="ml-1 text-xs text-fg-3">{r.type === 'spring' ? 'yay' : r.type}</span>
                  </td>
                  {SFIELDS.map((f) => (
                    <td key={f.k} className="px-3 py-1 text-right">
                      {!allowed(r.type).includes(f.k) ? (
                        <span className="text-fg-3"> </span>
                      ) : editable ? (
                        <StiffInput
                          v={r.s?.[f.k]}
                          f={f.f}
                          label={`${r.name} ${f.label}`}
                          onChange={(x) => setS(r.id, r.kind, { [f.k]: x })}
                        />
                      ) : r.s?.[f.k] != null ? (
                        nf((r.s[f.k] as number) * f.f, 4)
                      ) : (
                        <span className="text-fg-3">—</span>
                      )}
                      {f.k === 'axial' && r.s?.axial_ref && (
                        <div className="text-[10px] text-fg-3" title="Her analizde bu VEP çıktısından güncellenir">
                          ↻ {r.s.axial_ref}
                        </div>
                      )}
                    </td>
                  ))}
                  <td className="px-3 py-1 text-xs">
                    {r.s ? (
                      editable ? (
                        <Select
                          value={r.s.source}
                          aria-label={`${r.name} kaynak`}
                          onChange={(e) => setS(r.id, r.kind, { source: e.target.value as Source })}
                        >
                          {Object.entries(SOURCE).map(([k, v]) => (
                            <option key={k} value={k}>
                              {v}
                            </option>
                          ))}
                        </Select>
                      ) : (
                        <Badge tone={r.s.source === 'placeholder' ? 'fail' : 'muted'}>{SOURCE[r.s.source]}</Badge>
                      )
                    ) : (
                      <span className="text-fg-3">{r.type === 'spring' ? 'serbest' : 'rijit'}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!hasStiff && !preview && (
          <p className="text-sm text-fg-2">Sertlik girilmedi. "Yer tutucu sertlik ekle" ile başlayıp değerleri değiştirebilirsin.</p>
        )}
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex overflow-hidden rounded-md border border-line" role="group" aria-label="Esneklik yük durumu">
            {CASES.map((c) => (
              <button
                key={c.id}
                type="button"
                aria-pressed={kase === c.id}
                onClick={() => {
                  setKase(c.id);
                  if (c.id !== 'custom') void run(c.id);
                }}
                className={'px-3 py-1.5 text-sm ' + (kase === c.id ? 'bg-accent text-white' : 'hover:bg-panel-2')}
              >
                {c.name}
              </button>
            ))}
          </div>
          {kase === 'custom' && (
            <>
              {(['Fx', 'Fy', 'Fz'] as const).map((n, k) => (
                <Field key={n} label={`${n} [N]`}>
                  <Input className="w-24" value={F[k]} onChange={(e) => setF(F.map((x, q) => (q === k ? e.target.value : x)))} />
                </Field>
              ))}
              <Button variant="primary" disabled={busy || blocked} onClick={() => void run('custom')}>
                Çöz
              </Button>
            </>
          )}
        </div>
        {err && <p className="text-sm text-fail">{err}</p>}
        {res && w && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {(
                [
                  ['Δ toe', `${nf(deg(w.toe) ?? 0, 3)}°`, Fmag ? `${nf((deg(w.toe) ?? 0) / Fmag, 3)} °/kN` : ''],
                  ['Δ kamber', `${nf(deg(w.camber) ?? 0, 3)}°`, Fmag ? `${nf((deg(w.camber) ?? 0) / Fmag, 3)} °/kN` : ''],
                  ['Teker merkezi Δx', `${nf(mm(w.center?.[0] ?? 0), 3)} mm`, ''],
                  ['Teker merkezi Δy', `${nf(mm(w.center?.[1] ?? 0), 3)} mm`, ''],
                ] as const
              ).map(([k, v, s]) => (
                <div key={k} className="rounded-lg bg-panel-2 px-3 py-2">
                  <div className="text-xs text-fg-2">{k}</div>
                  <div className="num text-lg font-medium">{v}</div>
                  {s && <div className="num text-xs text-fg-3">{s} (|F| başına)</div>}
                </div>
              ))}
            </div>
            <p className="text-xs text-fg-2">
              {res.case_name}: temas kuvveti ({res.contact_force.map((v) => nf(v, 4)).join('; ')}) N · + toe-out, + kamber üst dışa ·{' '}
              {res.iterations} Newton adımı
            </p>
            {res.messages.map((m) => (
              <p key={m} className="text-sm text-warn">
                {m}
              </p>
            ))}
            <div className="overflow-x-auto rounded-lg border border-line">
              <table className="w-full text-sm">
                <caption className="px-3 py-2 text-left text-xs text-fg-2">Esnek elemanlar: sehim ve kuvvet</caption>
                <thead className="bg-panel-2 text-xs text-fg-2">
                  <tr>
                    <th className="px-3 py-1.5 text-left font-medium">Eleman</th>
                    <th className="px-3 py-1.5 text-right font-medium">Sehim [mm]</th>
                    <th className="px-3 py-1.5 text-right font-medium">Kuvvet [N]</th>
                    <th className="px-3 py-1.5 text-right font-medium">Dönme [°]</th>
                  </tr>
                </thead>
                <tbody className="num">
                  {res.elements.map((e) => (
                    <tr key={e.id} className="border-t border-line">
                      <td className="px-3 py-1.5">{e.name}</td>
                      <td className="px-3 py-1.5 text-right">
                        {nf(mm(typeof e.deflection === 'number' ? e.deflection : (e.deflection_magnitude ?? 0)), 3)}
                      </td>
                      <td className="px-3 py-1.5 text-right">
                        {e.axial != null ? <Axial v={e.axial} /> : nf(e.force_magnitude ?? 0, 4)}
                      </td>
                      <td className="px-3 py-1.5 text-right">
                        {e.rotation ? nf(deg(Math.hypot(...e.rotation)) ?? 0, 3) : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </Card>
  );
}

function SaveDialog({
  mode,
  onClose,
  onSave,
}: {
  mode: 'save' | 'revert';
  onClose: () => void;
  onSave: (reason: string, author: string) => Promise<void>;
}) {
  const [reason, setReason] = useState('');
  const [author, setAuthor] = useState(storage.get('vep.author') ?? '');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ok = reason.trim().length >= 3 && author.trim().length > 0;
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={mode === 'save' ? 'Mekanizmayı kaydet' : 'Sert nokta şablonuna dön'}
      description={
        mode === 'save'
          ? 'Tanım projeye kaydedilir; yeni revizyon oluşur, öncekinin tamamı revizyonda saklanır.'
          : 'Kayıtlı tanım silinir; mekanizma yeniden sert noktalardan kurulur. Eski tanım revizyonda kalır.'
      }
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            İptal
          </Button>
          <Button
            variant="primary"
            disabled={!ok || busy}
            onClick={async () => {
              setBusy(true);
              setErr(null);
              try {
                storage.set('vep.author', author.trim());
                await onSave(reason.trim(), author.trim());
              } catch (e) {
                setErr((e as Error).message);
                setBusy(false);
              }
            }}
          >
            {mode === 'save' ? 'Kaydet' : 'Şablona dön'}
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Field label="Sebep">
          <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="ör. pushrod salıncağa bağlandı" />
        </Field>
        <Field label="Adın">
          <Input value={author} onChange={(e) => setAuthor(e.target.value)} />
        </Field>
        {err && <p className="text-sm text-fail">{err}</p>}
      </div>
    </Dialog>
  );
}
