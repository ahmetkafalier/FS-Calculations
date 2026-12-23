import { ArrowRight, Loader2, Wand2 } from 'lucide-react';
import { useState } from 'react';

import { nf, STATUS } from '../lib/format';
import { go } from '../lib/router';
import { useStore } from '../lib/store';
import type { Advice, SideEffect } from '../lib/types';
import { Badge, Button, Mono } from './ui';

/** Bir gereksinim için öneri motoru: tek parametre değişiklikleri ve yan etkileri. */
export default function SuggestPanel({ requirementId }: { requirementId: string }) {
  const st = useStore();
  const [advice, setAdvice] = useState<Advice | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const live = st.backend?.mode === 'live';
  const staged = new Set(st.pending.map((p) => p.id));
  const isStaged = (pid: string) => staged.has(pid.replace(/\[[xyz]\]$/, ''));

  const run = async () => {
    if (!st.backend) return;
    setLoading(true);
    setErr(null);
    try {
      setAdvice(await st.backend.suggest(st.units, st.scenario, requirementId));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  if (!advice)
    return (
      <div>
        <Button size="sm" onClick={run} disabled={loading}>
          {loading ? <Loader2 className="size-3.5 animate-spin" /> : <Wand2 className="size-3.5" />}
          {loading ? 'Aranıyor…' : 'Çözüm öner'}
        </Button>
        {err && <div className="mt-2 text-xs text-fail">{err}</div>}
        {!err && (
          <div className="mt-1.5 text-xs text-fg-3">
            Etkili parametrelerin her birini tek başına değiştirerek gereksinimi geçiren en yakın değeri arar.
          </div>
        )}
      </div>
    );

  return (
    <div className="space-y-2">
      <div className="text-xs font-medium text-fg-2">
        Öneriler <span className="font-normal text-fg-3">(diğer parametreler sabit; {advice.evaluations ?? 0} analiz)</span>
      </div>
      {advice.note && <div className="text-xs text-fg-3">{advice.note}</div>}
      {advice.suggestions.map((s) => (
        <div key={s.param_id} className="rounded-lg border border-line bg-panel px-3 py-2">
          <div className="flex flex-wrap items-center gap-2">
            <button
              className="text-sm font-medium hover:text-accent"
              onClick={() => go('parameters', { id: s.param_id.replace(/\[[xyz]\]$/, '') })}
            >
              {s.name}
            </button>
            {s.found ? (
              <span className="num text-sm">
                {nf(s.current)} <ArrowRight className="inline size-3 text-fg-3" /> <b className="text-accent">{nf(s.proposed)}</b>{' '}
                <span className="text-fg-3">{s.unit_label}</span>
              </span>
            ) : (
              <span className="text-xs text-fg-3">{s.note}</span>
            )}
            {s.found && (
              <Button
                size="sm"
                variant="ghost"
                className="ml-auto"
                disabled={!live || isStaged(s.param_id)}
                title={live ? '' : 'Önizlemede değiştirilemez'}
                onClick={() => {
                  // Vektör bileşeni ("kimlik[z]"): bütün vektör, yalnız o bileşen değişmiş olarak bekleyenlere girer.
                  const m = /^(.*)\[([xyz])\]$/.exec(s.param_id);
                  const row = m ? st.params.find((p) => p.id === m[1]) : null;
                  const vec = row && Array.isArray(row.display_value) ? row.display_value : null;
                  const prev = st.pending.find((p) => p.id === (m ? m[1] : s.param_id));
                  const baseVec = prev && Array.isArray(prev.value) ? prev.value : vec;
                  st.stage(
                    m && baseVec
                      ? {
                          id: m[1],
                          name: row!.name,
                          value: baseVec.map((x, i) => (i === 'xyz'.indexOf(m[2]) ? s.proposed! : x)),
                          unit: s.unit,
                          unit_label: s.unit_label,
                          source: s.source_hint ?? 'estimated',
                          note: `Öneri motoru: ${advice.requirement.title}`,
                          previous: vec,
                        }
                      : {
                          id: s.param_id,
                          name: s.name,
                          value: s.proposed!,
                          unit: s.unit,
                          unit_label: s.unit_label,
                          source: s.source_hint ?? 'estimated',
                          note: `Öneri motoru: ${advice.requirement.title}`,
                          previous: s.current ?? null,
                        },
                  );
                }}
              >
                {isStaged(s.param_id) ? 'Bekleyenlerde' : 'Bekleyenlere ekle'}
              </Button>
            )}
          </div>
          {s.found && s.side_effects && (
            <div className="mt-1.5 space-y-1 text-xs">
              {s.requirement_value !== undefined && (
                <div className="text-fg-3">
                  Bu değerde gereksinim: {nf(s.requirement_value)} {s.requirement_unit}
                </div>
              )}
              {s.side_effects.worse.length === 0 ? (
                <div className="text-pass">Başka hiçbir gereksinim kötüleşmiyor.</div>
              ) : (
                <Effects label="Kötüleşen" items={s.side_effects.worse} />
              )}
              {s.side_effects.better.filter((b) => b.id !== advice.requirement.id).length > 0 && (
                <Effects label="İyileşen" items={s.side_effects.better.filter((b) => b.id !== advice.requirement.id)} />
              )}
            </div>
          )}
          <div className="mt-1">
            <Mono>{s.param_id}</Mono>
          </div>
        </div>
      ))}
    </div>
  );
}

function Effects({ label, items }: { label: string; items: SideEffect[] }) {
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="text-fg-3">{label}:</span>
      {items.map((e) => (
        <button key={e.id} onClick={() => go('requirements', { id: e.id })} title={e.title}>
          <Badge tone={STATUS[e.to].tone}>
            {e.gate} {e.title.length > 38 ? `${e.title.slice(0, 36)}…` : e.title} · {STATUS[e.from].label} → {STATUS[e.to].label}
          </Badge>
        </button>
      ))}
    </div>
  );
}
