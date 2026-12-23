import { Lock, LockOpen } from 'lucide-react';
import { useState } from 'react';

import { Badge, Button, Card, Mono } from '../components/ui';
import { fmtValue, SOURCE } from '../lib/format';
import { go } from '../lib/router';
import { useStore } from '../lib/store';

export default function Revisions() {
  const { revisions } = useStore();
  const [all, setAll] = useState<Set<number>>(new Set());
  return (
    <div className="space-y-3">
      {revisions.map((r) => {
        const show = all.has(r.number) ? r.changes : r.changes.slice(0, 12);
        return (
          <Card key={r.number}>
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-b border-line px-4 py-3">
              <span className="font-mono text-sm font-semibold">#{r.number}</span>
              <span className="text-sm font-medium">{r.reason}</span>
              <span className="ml-auto text-xs text-fg-3">
                {new Date(r.timestamp).toLocaleString('tr-TR')} · {r.author} · {r.scope} · {r.count} değişiklik
              </span>
            </div>
            {r.lock_changes && r.lock_changes.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 border-b border-line px-4 py-2 text-xs text-fg-2">
                Gate kilitleri:
                {r.lock_changes.map((lc) => (
                  <button key={lc.gate} onClick={() => go('gates', { gate: lc.gate })}>
                    <Badge tone={lc.locked ? 'pass' : 'warn'}>
                      {lc.locked ? <Lock className="size-2.5" /> : <LockOpen className="size-2.5" />}
                      {lc.gate} {lc.name}
                    </Badge>
                  </button>
                ))}
              </div>
            )}
            <table className="w-full table-fixed text-sm">
              <colgroup>
                <col />
                <col className="w-28" />
                <col className="w-6" />
                <col className="w-40" />
                <col className="w-36" />
              </colgroup>
              <tbody className="divide-y divide-line">
                {show.map((c) => (
                  <tr key={c.id} className="hover:bg-panel-2/60">
                    <td className="px-4 py-1.5">
                      <button className="text-left hover:text-accent" onClick={() => go('parameters', { id: c.id })}>
                        {c.name}
                      </button>
                      <div>
                        <Mono>{c.id}</Mono>
                      </div>
                    </td>
                    <td className="num px-3 py-1.5 text-right text-fg-3">
                      {c.before ? fmtValue(c.before.display_value ?? c.before.si_value) : '—'}
                    </td>
                    <td className="px-1 text-fg-3">→</td>
                    <td className="num px-3 py-1.5 font-medium">
                      {c.after ? fmtValue(c.after.display_value ?? c.after.si_value) : 'silindi'}{' '}
                      <span className="font-normal text-fg-3">{c.after?.unit_label}</span>
                    </td>
                    <td className="px-4 py-1.5">{c.after?.source && <Badge>{SOURCE[c.after.source]}</Badge>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {r.changes.length > show.length && (
              <div className="border-t border-line px-4 py-2">
                <Button size="sm" variant="ghost" onClick={() => setAll(new Set([...all, r.number]))}>
                  {r.changes.length - show.length} değişiklik daha
                </Button>
              </div>
            )}
          </Card>
        );
      })}
    </div>
  );
}
