import katex from 'katex';
import 'katex/dist/katex.min.css';
import { useEffect, useMemo, useState } from 'react';

import { Bknz } from '../components/Bknz';
import CurvesCard from '../components/CurvesCard';
import { Badge, Card, CardHeader, cn, DOT, Mono } from '../components/ui';
import { MODULE_STATUS, nf, SOURCE, VALIDATION } from '../lib/format';
import { go, type Route } from '../lib/router';
import { useStore } from '../lib/store';
import type { ModuleView, Source } from '../lib/types';

function Tex({ src }: { src: string }) {
  const html = useMemo(() => {
    try {
      return katex.renderToString(src, { throwOnError: false, displayMode: true });
    } catch {
      return null;
    }
  }, [src]);
  return html ? (
    <div className="overflow-x-auto" dangerouslySetInnerHTML={{ __html: html }} />
  ) : (
    <code className="font-mono text-xs">{src}</code>
  );
}

const SEV_TONE: Record<string, string> = { info: 'info', warning: 'warn', error: 'fail' };

export default function Results({ route }: { route: Route }) {
  const { evaluation } = useStore();
  const mods = evaluation?.analysis.modules ?? [];
  const sel = route.q.get('module') ?? mods[0]?.module_id;
  const focus = route.q.get('id');
  const m = mods.find((x) => x.module_id === sel) ?? mods[0];
  const [, force] = useState(0);
  useEffect(() => {
    if (focus) requestAnimationFrame(() => document.getElementById(`o-${focus}`)?.scrollIntoView?.({ block: "center" }));
    force((x) => x + 1);
  }, [focus, sel]);

  return (
    <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
      <Card className="h-fit">
        <div className="max-h-[75vh] overflow-auto p-2">
          {mods.map((x) => (
            <button
              key={x.module_id}
              onClick={() => go('results', { module: x.module_id })}
              className={cn(
                'flex w-full items-center gap-2 rounded-lg px-3 py-1.5 text-left text-sm text-fg-2 hover:bg-panel-2',
                x.module_id === m?.module_id && 'bg-accent-soft font-medium text-accent hover:bg-accent-soft',
              )}
            >
              <span className={cn('size-2 shrink-0 rounded-full', DOT[MODULE_STATUS[x.status].tone])} />
              <span className="truncate font-mono text-xs">{x.module_id}</span>
            </button>
          ))}
        </div>
      </Card>
      {m && (
        <div className="min-w-0 space-y-4">
          {['suspension_kinematics', 'rear_suspension_kinematics', 'rocker_kinematics', 'rear_rocker_kinematics'].includes(m.module_id) && <CurvesCard />}
          <ModuleDetail m={m} focus={focus} />
        </div>
      )}
    </div>
  );
}

function ModuleDetail({ m, focus }: { m: ModuleView; focus: string | null }) {
  const st = MODULE_STATUS[m.status];
  return (
    <div className="min-w-0 space-y-4">
      <Card>
        <div className="space-y-3 px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={st.tone}>{st.label}</Badge>
            <Badge tone={m.validation === 'unverified' ? 'muted' : 'pass'}>{VALIDATION[m.validation]}</Badge>
            <Mono>
              {m.module_id} {m.version}
            </Mono>
            <Bknz id={`module:${m.module_id}`} />
            <span className="num ml-auto text-xs text-fg-3">{nf(m.duration_ms, 2)} ms</span>
          </div>
          <h2 className="text-lg font-semibold">{m.title}</h2>
          <p className="text-sm text-fg-2">{m.description}</p>
          <p className="text-xs text-fg-3">
            <b className="font-medium text-fg-2">Yöntem:</b> {m.method}
          </p>
          {m.evidence.length > 0 && (
            <p className="text-xs text-fg-3">
              <b className="font-medium text-fg-2">Doğrulama kanıtı:</b> {m.evidence.join(' · ')}
            </p>
          )}
          <div className="flex flex-wrap gap-1.5 text-xs text-fg-3">
            Girdi kaynakları:
            {Object.entries(m.input_sources).map(([k, n]) => (
              <Badge key={k} tone={k === 'placeholder' ? 'fail' : 'muted'}>
                {SOURCE[k as Source] ?? k} {n}
              </Badge>
            ))}
          </div>
        </div>
        {m.diagnostics.length > 0 && (
          <div className="space-y-1.5 border-t border-line px-5 py-3">
            {m.diagnostics.map((d, i) => (
              <div key={i} className="flex items-start gap-2 text-sm">
                <Badge tone={SEV_TONE[d.severity]}>{d.severity}</Badge>
                <span>{d.message}</span>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card className="overflow-hidden">
        <CardHeader title="Çıktılar" sub={m.outputs.length ? `${m.outputs.length} büyüklük` : 'Modül çalışmadı; çıktı yok.'} />
        {m.outputs.length > 0 && (
          <table className="w-full text-sm">
            <tbody className="divide-y divide-line">
              {m.outputs.map((o) => (
                <tr key={o.id} id={`o-${o.id}`} className={cn(o.id === focus && 'bg-accent-soft/50')}>
                  <td className="px-5 py-2">
                    <Mono className="text-fg-2">{o.id.split('.')[1]}</Mono>
                    <Bknz id={`output:${o.id}`} label="" className="ml-1 align-middle" />
                    {o.description && <div className="text-xs text-fg-3">{o.description}</div>}
                  </td>
                  <td className="num px-3 py-2 text-right font-medium whitespace-nowrap">{nf(o.display_value, 5)}</td>
                  <td className="w-24 px-3 py-2 text-fg-3">{o.unit_label}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title="Denklemler" />
          <div className="divide-y divide-line">
            {m.equations.map((e) => (
              <div key={e.id} className="px-5 py-3">
                <Tex src={e.latex} />
                <div className="mt-1 text-xs text-fg-3">{e.description}</div>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <CardHeader title="Varsayımlar ve kaynaklar" />
          <div className="space-y-3 px-5 py-3 text-sm">
            <ul className="list-disc space-y-1 pl-4 text-fg-2">
              {m.assumptions.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
            <ul className="space-y-0.5 text-xs text-fg-3">
              {m.references.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </div>
        </Card>
      </div>
    </div>
  );
}
