import { useMemo, useState } from 'react';

import { nf, SOURCE } from '../lib/format';
import { parseHardpointTable } from '../lib/hardpointTable';
import { useStore } from '../lib/store';
import type { Source } from '../lib/types';
import { Button, Dialog, Field, Input, Select } from './ui';

const SOURCES: Source[] = ['design_target', 'measured', 'estimated'];

/**
 * CAD ya da Excel'den sert nokta tablosu yapıştırma. Satırlar önizlenir; onaylanınca bekleyen değişikliklere eklenir.
 * Kayıt her zamanki gibi "Kaydet" ile, sebep ve (gerekirse) kilit onayıyla yapılır.
 */
export default function PasteHardpointsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const st = useStore();
  const [text, setText] = useState('');
  const [source, setSource] = useState<Source>('design_target');
  const [note, setNote] = useState('CAD modelinden toplu giriş');
  const res = useMemo(() => parseHardpointTable(text, st.params), [text, st.params]);
  const unit = st.params.find((p) => p.group === 'hardpoints')?.display_unit ?? 'mm';
  const changed = res.rows.filter((r) => !r.previous || r.value.some((v, k) => Math.abs(v - r.previous![k]) > 1e-9));
  const close = () => {
    setText('');
    onClose();
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => !o && close()}
      wide
      title="Sert noktaları tablodan yapıştır"
      description={`Her satır: nokta adı, x, y, z (${unit}). Excel'den, CAD ölçü tablosundan ya da indirdiğin CSV şablonundan kopyala.`}
      footer={
        <>
          <Button variant="ghost" onClick={close}>
            İptal
          </Button>
          <Button
            variant="primary"
            disabled={changed.length === 0 || !note.trim()}
            onClick={() => {
              for (const r of changed)
                st.stage({
                  id: r.id,
                  name: r.name,
                  value: r.value,
                  unit,
                  unit_label: unit,
                  source,
                  note: note.trim(),
                  previous: r.previous,
                });
              close();
            }}
          >
            {changed.length} noktayı bekleyenlere ekle (henüz kaydetmez)
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={8}
          spellCheck={false}
          aria-label="Yapıştırılan tablo"
          placeholder={'rear_lower_ball_joint;-1535,0;585,0;118,0\nArka üst rotil (dış)\t-1530\t560\t305'}
          className="w-full rounded-md border border-line bg-panel px-3 py-2 font-mono text-xs outline-none focus:border-accent"
        />
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Veri kaynağı" hint="CAD'deki tasarım değeri için 'Tasarım hedefi'; araç üzerinde ölçtüysen 'Ölçülmüş'.">
            <Select value={source} onChange={(e) => setSource(e.target.value as Source)}>
              {SOURCES.map((s) => (
                <option key={s} value={s}>
                  {SOURCE[s]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Not (her noktaya yazılır)">
            <Input value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
        </div>
        {res.errors.length > 0 && (
          <div className="rounded-lg border border-fail/40 bg-fail-soft px-3 py-2 text-xs">
            <p className="mb-1 font-medium text-fail">{res.errors.length} satır alınmadı</p>
            <ul className="space-y-0.5">
              {res.errors.slice(0, 12).map((e) => (
                <li key={e.line}>
                  <span className="num text-fg-2">{e.line}. satır:</span> {e.reason}
                </li>
              ))}
            </ul>
          </div>
        )}
        {res.rows.length > 0 && (
          <div className="overflow-x-auto rounded-lg border border-line">
            <table className="w-full text-sm">
              <thead className="bg-panel-2 text-xs text-fg-2">
                <tr>
                  <th className="px-3 py-1.5 text-left font-medium">Nokta</th>
                  <th className="px-3 py-1.5 text-right font-medium">Şimdiki (x, y, z)</th>
                  <th className="px-3 py-1.5 text-right font-medium">Yeni (x, y, z)</th>
                  <th className="px-3 py-1.5 text-right font-medium">En büyük fark</th>
                </tr>
              </thead>
              <tbody className="num">
                {res.rows.map((r) => {
                  const d = r.previous ? Math.max(...r.value.map((v, k) => Math.abs(v - r.previous![k]))) : null;
                  const row = st.params.find((p) => p.id === r.id);
                  return (
                    <tr key={r.id} className="border-t border-line">
                      <td className="px-3 py-1.5">
                        {r.name}
                        {row?.source === 'placeholder' && <span className="ml-1.5 text-xs text-fail">yer tutucu</span>}
                        {row?.gate_locked && <span className="ml-1.5 text-xs text-warn">kilitli gate</span>}
                      </td>
                      <td className="px-3 py-1.5 text-right text-fg-2">
                        {r.previous ? r.previous.map((v) => nf(v, 5)).join('; ') : 'girilmedi'}
                      </td>
                      <td className="px-3 py-1.5 text-right">{r.value.map((v) => nf(v, 5)).join('; ')}</td>
                      <td className="px-3 py-1.5 text-right">
                        {d === null ? 'yeni' : d < 1e-9 ? <span className="text-fg-3">aynı</span> : `${nf(d, 4)} ${unit}`}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Dialog>
  );
}
