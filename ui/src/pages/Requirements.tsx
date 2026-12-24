import { ChevronRight, Search } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';

import { Bknz } from '../components/Bknz';
import SuggestPanel from '../components/SuggestPanel';
import { Badge, Card, cn, Empty, Input, Mono, Select, StatusBadge } from '../components/ui';
import { BASIS, GATE_NAME, GATES, nf, STATUS, STATUS_ORDER } from '../lib/format';
import { go, type Route } from '../lib/router';
import { useStore } from '../lib/store';
import type { Basis, RequirementResult, Status } from '../lib/types';

const SYM: Record<string, string> = { '<=': '≤', '>=': '≥', '<': '<', '>': '>' };
const GATE_ORDER = GATES.flatMap((d) => d.gates.map((g) => g.id));

export default function Requirements({ route }: { route: Route }) {
  const { evaluation, params } = useStore();
  const [q, setQ] = useState('');
  const [status, setStatus] = useState<Status | ''>((route.q.get('status') as Status) || '');
  const [basis, setBasis] = useState<Basis | ''>('');
  const [dept, setDept] = useState('');
  const gate = route.q.get('gate') ?? '';
  const focus = route.q.get('id');
  const [open, setOpen] = useState<Set<string>>(new Set(focus ? [focus] : []));

  useEffect(() => {
    if (focus) {
      setOpen((o) => new Set([...o, focus]));
      requestAnimationFrame(() => document.getElementById(`req-${focus}`)?.scrollIntoView?.({ block: "center" }));
    }
  }, [focus]);
  useEffect(() => setStatus((route.q.get('status') as Status) || ''), [route.q]);

  const results = evaluation?.requirements.results ?? [];
  const names = useMemo(() => new Map(params.map((p) => [p.id, p.name])), [params]);
  const filtered = results.filter(
    (r) =>
      (!status || r.status === status) &&
      (!basis || r.basis === basis) &&
      (!dept || r.department === dept) &&
      (!gate || r.gate === gate || r.related_gates.includes(gate)) &&
      (!q || `${r.title} ${r.id} ${r.message}`.toLocaleLowerCase('tr').includes(q.toLocaleLowerCase('tr'))),
  );
  const groups = GATE_ORDER.map((g) => ({ g, rs: filtered.filter((r) => r.gate === g) })).filter((x) => x.rs.length);
  const depts = [...new Set(results.map((r) => r.department))];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-56 flex-1">
          <Search className="pointer-events-none absolute top-2.5 left-3 size-4 text-fg-3" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Gereksinim ara" className="pl-9" />
        </div>
        <Select value={status} onChange={(e) => setStatus(e.target.value as Status | '')}>
          <option value="">Bütün durumlar</option>
          {STATUS_ORDER.map((s) => (
            <option key={s} value={s}>
              {STATUS[s].label} ({evaluation?.requirements.counts[s] ?? 0})
            </option>
          ))}
        </Select>
        <Select value={dept} onChange={(e) => setDept(e.target.value)}>
          <option value="">Bütün departmanlar</option>
          {depts.map((d) => (
            <option key={d}>{d}</option>
          ))}
        </Select>
        <Select value={basis} onChange={(e) => setBasis(e.target.value as Basis | '')}>
          <option value="">Bütün dayanaklar</option>
          {Object.entries(BASIS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Select>
        <Select value={gate} onChange={(e) => go('requirements', e.target.value ? { gate: e.target.value } : {})}>
          <option value="">Bütün gate'ler</option>
          {GATE_ORDER.map((g) => (
            <option key={g} value={g}>
              {g} · {GATE_NAME[g]}
            </option>
          ))}
        </Select>
      </div>

      {gate && (
        <div className="text-xs text-fg-3">
          {gate} kapsamında gösteriliyor: kendi gereksinimleri ve {gate}'yi ilgilendiren diğer gate'lerin
          gereksinimleri.
        </div>
      )}

      {groups.length === 0 && (
        <Card>
          <Empty>Filtreye uyan gereksinim yok.</Empty>
        </Card>
      )}
      {groups.map(({ g, rs }) => (
        <Card key={g}>
          <div className="flex items-center gap-2 border-b border-line px-4 py-2.5">
            <span className="font-mono text-xs font-semibold">{g}</span>
            <span className="text-sm font-medium">{GATE_NAME[g]}</span>
            <span className="ml-auto text-xs text-fg-3">{rs.length} gereksinim</span>
          </div>
          <div className="divide-y divide-line">
            {rs.map((r) => (
              <Row
                key={r.id}
                r={r}
                names={names}
                open={open.has(r.id)}
                highlight={r.id === focus}
                toggle={() =>
                  setOpen((o) => {
                    const n = new Set(o);
                    if (n.has(r.id)) n.delete(r.id);
                    else n.add(r.id);
                    return n;
                  })
                }
              />
            ))}
          </div>
        </Card>
      ))}
    </div>
  );
}

function Row({
  r,
  names,
  open,
  toggle,
  highlight,
}: {
  r: RequirementResult;
  names: Map<string, string>;
  open: boolean;
  toggle: () => void;
  highlight: boolean;
}) {
  return (
    <div id={`req-${r.id}`} className={cn(highlight && 'bg-accent-soft/40')}>
      <button onClick={toggle} className="flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-panel-2">
        <ChevronRight className={cn('mt-0.5 size-4 shrink-0 text-fg-3 transition', open && 'rotate-90')} />
        <div className="w-32 shrink-0">
          <StatusBadge status={r.status} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="text-sm">{r.title}</div>
          <div className="mt-0.5 text-xs text-fg-3">{r.message}</div>
        </div>
        {r.provisional?.length ? (
          <Badge tone="fail" className="shrink-0" >
            <span title={`Yer tutucu girdiler: ${r.provisional.join(', ')}`}>Geçici</span>
          </Badge>
        ) : null}
        <Badge tone={r.basis === 'fs_rule' ? 'accent' : 'muted'} className="hidden sm:inline-flex">
          {BASIS[r.basis]}
        </Badge>
      </button>
      {open && (
        <div className="grid gap-4 border-t border-dashed border-line bg-panel-2/50 px-4 py-3 pl-11 text-sm md:grid-cols-2">
          <div className="space-y-3">
            <div className="-mt-1 flex items-center gap-2 text-xs text-fg-3">
              <span className="font-mono">{r.id}</span>
              <Bknz id={`req:${r.id}`} />
            </div>
            <div>
              <div className="mb-1 text-xs font-medium text-fg-2">Sınırlar</div>
              {r.bounds.length === 0 ? (
                <div className="text-xs text-fg-3">{r.missing.length ? 'Değerlendirilemedi.' : '—'}</div>
              ) : (
                <table className="w-full text-xs">
                  <thead className="text-fg-3">
                    <tr>
                      <th className="py-1 text-left font-normal">Koşul</th>
                      <th className="py-1 text-left font-normal">Kaynak</th>
                      <th className="py-1 text-left font-normal">İhlalde</th>
                      <th className="py-1 text-right font-normal">Pay</th>
                    </tr>
                  </thead>
                  <tbody>
                    {r.bounds.map((b, i) => (
                      <tr key={i} className="border-t border-line">
                        <td className="py-1.5">
                          <span className={b.holds ? 'text-pass' : 'text-fail'}>{b.holds ? '✓' : '✗'}</span> {SYM[b.op]}{' '}
                          <span className="num">{nf(b.display_limit)}</span> {r.unit_label}
                        </td>
                        <td className="py-1.5">
                          {b.limit_source === 'sabit' ? 'sabit' : <ParamLink id={b.limit_source} names={names} />}
                        </td>
                        <td className="py-1.5">{STATUS[b.severity].label}</td>
                        <td className={cn('num py-1.5 text-right', (b.display_margin ?? -1) < 0 && 'text-fail')}>
                          {nf(b.display_margin)} {r.unit_label}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            {r.missing.length > 0 && (
              <div>
                <div className="mb-1 text-xs font-medium text-fg-2">Eksik girdiler</div>
                <div className="flex flex-wrap gap-1">
                  {r.missing.map((m) => (
                    <Mono key={m}>{m}</Mono>
                  ))}
                </div>
              </div>
            )}
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-fg-3">
              <Mono>{r.id}</Mono>
              <span>sürüm {r.version}</span>
              <span>{r.department}</span>
              {r.related_gates.length > 0 && (
                <span>
                  İlgili gate'ler:{' '}
                  {r.related_gates.map((g) => (
                    <button key={g} className="mr-1 font-mono text-accent hover:underline" onClick={() => go('requirements', { gate: g })}>
                      {g}
                    </button>
                  ))}
                </span>
              )}
            </div>
          </div>
          <div className="space-y-3">
            {['fail', 'warn', 'info'].includes(r.status) && r.levers.length > 0 && <SuggestPanel requirementId={r.id} />}
            {r.levers.length > 0 && (
              <div>
                <div className="mb-1 text-xs font-medium text-fg-2">Etkili parametreler</div>
                <div className="flex flex-wrap gap-1.5">
                  {r.levers.map((l) => (
                    <span key={l} className="inline-flex items-center gap-0.5">
                      <ParamLink id={l} names={names} chip />
                      <button
                        className="rounded px-1 text-[11px] text-fg-3 hover:text-accent"
                        title="Etki analizi"
                        onClick={() => go('parameters', { id: l, sweep: l })}
                      >
                        tara
                      </button>
                    </span>
                  ))}
                </div>
              </div>
            )}
            {r.references.length > 0 && (
              <div>
                <div className="mb-1 text-xs font-medium text-fg-2">Kaynak</div>
                <ul className="space-y-0.5 text-xs text-fg-2">
                  {r.references.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function ParamLink({ id, names, chip }: { id: string; names: Map<string, string>; chip?: boolean }) {
  const isParam = names.has(id);
  const label = names.get(id) ?? id;
  const onClick = () => (isParam ? go('parameters', { id }) : go('results', { module: id.split('.')[0], id }));
  return (
    <button
      onClick={onClick}
      title={id}
      className={cn(
        'text-left text-accent hover:underline',
        chip && 'rounded-md border border-line bg-panel px-2 py-0.5 text-xs text-fg-2 hover:border-accent hover:text-accent hover:no-underline',
      )}
    >
      {label}
    </button>
  );
}
