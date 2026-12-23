import { KeyRound } from 'lucide-react';
import { useState } from 'react';

import { useStore } from '../lib/store';
import { Button, Input } from './ui';

/** Takım şifresi (K-018): hesap yok, takımın tek bir şifresi var. */
export default function LoginScreen() {
  const st = useStore();
  const [pw, setPw] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    setErr(await st.login(pw));
    setBusy(false);
  };
  return (
    <div className="flex h-full items-center justify-center p-6">
      <form
        className="w-full max-w-sm space-y-4 rounded-xl border border-line bg-panel p-6 shadow-sm"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div>
          <div className="text-[11px] font-semibold tracking-[0.14em] text-fg-3 uppercase">KOU Formula</div>
          <div className="mt-0.5 text-base font-semibold">Vehicle Engineering Platform</div>
        </div>
        <p className="text-sm text-fg-2">Takım şifresiyle gir. Hesap yok; yaptığın değişikliklerde adını “Yapan” alanına yazarsın.</p>
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-fg-2">Takım şifresi</span>
          <Input type="password" autoFocus autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} />
        </label>
        {err && <div className="rounded-lg bg-fail/10 px-3 py-2 text-xs text-fail">{err}</div>}
        <Button variant="primary" className="w-full" disabled={!pw || busy} type="submit">
          <KeyRound className="size-4" /> {busy ? 'Giriliyor…' : 'Gir'}
        </Button>
      </form>
    </div>
  );
}
