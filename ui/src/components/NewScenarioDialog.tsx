import { useState } from 'react';

import { storage, useStore } from '../lib/store';
import { Button, Dialog, Field, Input, Select } from './ui';

export default function NewScenarioDialog({ onClose }: { onClose: () => void }) {
  const st = useStore();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [author, setAuthor] = useState(storage.get('vep.author') ?? '');
  const [copy, setCopy] = useState(st.scenario);
  const ok = name.trim().length > 0 && author.trim().length > 0;
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title="Yeni senaryo"
      description="Senaryo, temel setten farkları tutar. Temel set değişince farkı olmayan değerler senaryoya da yansır."
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            İptal
          </Button>
          <Button
            variant="primary"
            disabled={!ok || !!st.busy}
            onClick={async () => {
              storage.set('vep.author', author.trim());
              await st.createScenario({
                name: name.trim(),
                description: description.trim(),
                author: author.trim(),
                copy_from: copy === 'base' ? null : copy,
              });
              onClose();
            }}
          >
            Oluştur ve geç
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Ad">
          <Input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="ör. LLTD %48, sert arka yay" />
        </Field>
        <Field label="Açıklama" hint="Neyi denediğini yaz; karşılaştırmada görünür.">
          <Input value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <Field label="Başlangıç" hint="Başka bir senaryonun farklarıyla başlayabilirsin.">
          <Select value={copy} onChange={(e) => setCopy(e.target.value)} className="w-full">
            {st.scenarios.map((x) => (
              <option key={x.id} value={x.id}>
                {x.id === 'base' ? 'Temel set (fark yok)' : `${x.name} (${x.overrides} fark)`}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Yapan">
          <Input value={author} onChange={(e) => setAuthor(e.target.value)} />
        </Field>
      </div>
    </Dialog>
  );
}
