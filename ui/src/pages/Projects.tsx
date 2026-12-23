import { CircleDot, Download, FileUp, FolderPlus, PackageOpen, Upload } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';

import { Badge, Button, Card, cn, Dialog, Empty, Field, Input, Mono, Select } from '../components/ui';
import { lockedDetail, type LockedDetail, type PlaceholderSet, type ProjectInfo, type TireChoice, type TireInfo } from '../lib/api';
import { go } from '../lib/router';
import { storage, useStore } from '../lib/store';
import { LockConsent } from './Parameters';

type Modal =
  | { kind: 'new' }
  | { kind: 'import' }
  | { kind: 'tire'; project: ProjectInfo }
  | { kind: 'placeholders'; project: ProjectInfo }
  | null;

/** Çalışma alanındaki projeler: aç, oluştur, Gate VD'den içe aktar, lastik dosyası ekle, yer tutucu doldur. */
export default function Projects() {
  const st = useStore();
  const [modal, setModal] = useState<Modal>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const ws = st.workspace;
  const current = st.backend?.mode === 'live' ? st.backend.project : null;

  useEffect(() => {
    void st.refreshProjects().catch(() => undefined);
    // yalnız sayfa açılınca (bağımlılıklar bilerek boş)
  }, []);

  if (!ws)
    return (
      <Card>
        <Empty>
          Önizleme salt okunur: proje oluşturma ve içe aktarma yerel sunucuda çalışır (<Mono>vep serve --workspace
          &lt;klasör&gt;</Mono>).
        </Empty>
      </Card>
    );

  // open: yeni oluşan proje açılır; touched: değişen proje açıksa yeniden yüklenir (başka projeye geçilmez)
  const done = async (text: string, how?: { open?: string; touched?: string }) => {
    setModal(null);
    setMsg(text);
    await st.refreshProjects();
    if (how?.open) st.openProject(how.open);
    else if (how?.touched && how.touched === current) await st.reload();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex-1 text-sm text-fg-2">
          {st.projects.length} proje. Her proje çalışma alanında bir klasör; değerler, revizyonlar ve dosyalar orada.
        </div>
        <Button variant="outline" onClick={() => setModal({ kind: 'import' })}>
          <FileUp className="size-4" /> Gate VD'den içe aktar
        </Button>
        <Button variant="primary" onClick={() => setModal({ kind: 'new' })}>
          <FolderPlus className="size-4" /> Yeni proje
        </Button>
      </div>
      {msg && (
        <div className="flex items-center gap-3 rounded-lg border border-pass/40 bg-pass/5 px-4 py-2 text-sm">
          <span className="flex-1">{msg}</span>
          <button className="text-xs text-fg-3 hover:text-fg" onClick={() => setMsg(null)}>
            Kapat
          </button>
        </div>
      )}
      {st.projects.length === 0 ? (
        <Card>
          <Empty>
            Çalışma alanında proje yok. Boş bir proje oluştur ya da Gate VD'den dışa aktardığın proje dosyasını içe aktar.
          </Empty>
        </Card>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {st.projects.map((p) => (
            <ProjectCard
              key={p.path}
              p={p}
              active={p.path === current}
              onOpen={() => {
                if (p.path !== current) st.openProject(p.path);
                go('overview');
              }}
              onTire={() => setModal({ kind: 'tire', project: p })}
              onPlaceholders={() => setModal({ kind: 'placeholders', project: p })}
            />
          ))}
        </div>
      )}
      {modal?.kind === 'new' && <NewProjectDialog onClose={() => setModal(null)} onDone={done} />}
      {modal?.kind === 'import' && <ImportDialog onClose={() => setModal(null)} onDone={done} />}
      {modal?.kind === 'tire' && <TireDialog p={modal.project} onClose={() => setModal(null)} onDone={done} />}
      {modal?.kind === 'placeholders' && (
        <PlaceholderDialog p={modal.project} onClose={() => setModal(null)} onDone={done} />
      )}
    </div>
  );
}

function ProjectCard({
  p,
  active,
  onOpen,
  onTire,
  onPlaceholders,
}: {
  p: ProjectInfo;
  active: boolean;
  onOpen: () => void;
  onTire: () => void;
  onPlaceholders: () => void;
}) {
  const filled = p.parameters ?? 0;
  const total = p.catalog ?? filled;
  const veh = [p.vehicle?.season, p.vehicle?.team, p.vehicle?.class].filter(Boolean).join(' · ');
  return (
    <Card className={cn('flex flex-col', active && 'border-accent/60')}>
      <div className="flex-1 space-y-3 px-4 py-3">
        <div className="flex items-start gap-2">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 font-semibold">
              {active && <CircleDot className="size-3.5 text-accent" aria-label="açık proje" />}
              <span className="truncate">{p.name}</span>
            </div>
            <Mono>{p.path}</Mono>
            {veh && <div className="mt-0.5 text-xs text-fg-3">{veh}</div>}
          </div>
          <Badge>rev {p.revision}</Badge>
        </div>
        <div>
          <div className="mb-1 flex justify-between text-xs text-fg-2">
            <span>Parametreler</span>
            <span className="num">
              {filled}/{total}
            </span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-panel-2">
            <div className="h-full rounded-full bg-accent" style={{ width: `${total ? (100 * filled) / total : 0}%` }} />
          </div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {p.tires?.length ? <Badge tone="pass">Lastik dosyası var</Badge> : <Badge tone="warn">Lastik dosyası yok</Badge>}
          {(p.placeholders ?? 0) > 0 && <Badge tone="fail">{p.placeholders} yer tutucu</Badge>}
          {(p.scenarios ?? 0) > 0 && <Badge>{p.scenarios} senaryo</Badge>}
        </div>
      </div>
      <div className="flex flex-wrap gap-1 border-t border-line px-3 py-2">
        <Button size="sm" variant={active ? 'outline' : 'primary'} onClick={onOpen}>
          {active ? 'Genel bakışa git' : 'Aç'}
        </Button>
        <span className="flex-1" />
        <Button size="sm" variant="ghost" onClick={onTire} title="MF 6.1 .tir dosyası ekle ve ata">
          <Upload className="size-3.5" /> Lastik
        </Button>
        <Button size="sm" variant="ghost" onClick={onPlaceholders} title="Eksik parametreleri yer tutucuyla doldur">
          <PackageOpen className="size-3.5" /> Yer tutucu
        </Button>
        <a
          href={`projects/${p.path.split('/').map(encodeURIComponent).join('/')}/export`}
          download
          title="Proje klasörünün tamamı (parametreler, revizyonlar, analizler, lastik) zip olarak"
          className="inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium text-fg-2 hover:bg-panel-2"
        >
          <Download className="size-3.5" /> Yedek
        </a>
      </div>
    </Card>
  );
}

type DoneFn = (text: string, how?: { open?: string; touched?: string }) => Promise<void>;

function useAuthor() {
  const [author, setAuthor] = useState(storage.get('vep.author') ?? '');
  const save = () => storage.set('vep.author', author.trim());
  return [author, setAuthor, save] as const;
}

/** Diyalog altı: hata mesajı ve gönder düğmesi; istek sürerken düğme kilitli.
 *  Sunucu 409 (kilitli gate) dönerse ``locked`` dolar; kişi onaylayınca ``unlock`` ile yeniden gönderilir. */
function useSubmit(run: (unlock: boolean) => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [locked, setLocked] = useState<LockedDetail | null>(null);
  const [unlock, setUnlock] = useState(false);
  const go = async () => {
    setBusy(true);
    setErr(null);
    try {
      await run(!!locked && unlock);
    } catch (e) {
      const d = lockedDetail(e);
      if (d) setLocked(d);
      else setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const consent = locked ? (
    <LockConsent touched={locked.gates} cascade={locked.cascade} checked={unlock} onChange={setUnlock} />
  ) : null;
  return { busy, err, go, consent, blocked: !!locked && !unlock };
}

function Footer({ onClose, ok, busy, label, run }: { onClose: () => void; ok: boolean; busy: boolean; label: string; run: () => void }) {
  return (
    <>
      <Button variant="ghost" onClick={onClose}>
        İptal
      </Button>
      <Button variant="primary" disabled={!ok || busy} onClick={run}>
        {busy ? 'Çalışıyor…' : label}
      </Button>
    </>
  );
}

function ErrorLine({ err }: { err: string | null }) {
  return err ? <div className="rounded-lg bg-fail/10 px-3 py-2 text-xs text-fail">{err}</div> : null;
}

function NewProjectDialog({ onClose, onDone }: { onClose: () => void; onDone: DoneFn }) {
  const st = useStore();
  const [name, setName] = useState('');
  const [season, setSeason] = useState('');
  const [team, setTeam] = useState('KOU Formula');
  const [klass, setKlass] = useState('CV');
  const ok = name.trim().length > 0;
  const s = useSubmit(async () => {
    const p = await st.workspace!.createProject({ name: name.trim(), vehicle: { season, team, class: klass } });
    await onDone(`"${p.name}" oluşturuldu. Değerleri Parametreler → Girilmemiş listesinden gir.`, { open: p.path });
    go('parameters', { group: 'missing' });
  });
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title="Yeni proje"
      description="Boş proje: hiçbir değer girilmemiş. Eksik girdisi olan modüller çalışmaz ve bunu söyler; varsayılan değer kullanılmaz."
      footer={<Footer onClose={onClose} ok={ok} busy={s.busy} label="Oluştur" run={s.go} />}
    >
      <div className="space-y-3">
        <Field label="Proje adı">
          <Input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Örn. FS08" />
        </Field>
        <div className="grid grid-cols-3 gap-3">
          <Field label="Sezon">
            <Input value={season} onChange={(e) => setSeason(e.target.value)} placeholder="2027" />
          </Field>
          <Field label="Takım">
            <Input value={team} onChange={(e) => setTeam(e.target.value)} />
          </Field>
          <Field label="Sınıf">
            <Select value={klass} onChange={(e) => setKlass(e.target.value)} className="w-full">
              <option value="CV">CV (içten yanmalı)</option>
              <option value="EV">EV</option>
              <option value="DV">DV</option>
            </Select>
          </Field>
        </div>
        <ErrorLine err={s.err} />
      </div>
    </Dialog>
  );
}

/** Dosya seçici: metni okur. */
function FilePick({ accept, label, onText }: { accept: string; label: string; onText: (name: string, text: string) => void }) {
  const ref = useRef<HTMLInputElement>(null);
  const [name, setName] = useState('');
  return (
    <div className="flex items-center gap-2">
      <input
        ref={ref}
        type="file"
        accept={accept}
        className="hidden"
        aria-label={label}
        onChange={async (e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          setName(f.name);
          onText(f.name, await f.text());
        }}
      />
      <Button size="sm" variant="outline" onClick={() => ref.current?.click()}>
        <Upload className="size-3.5" /> {label}
      </Button>
      <span className="truncate text-xs text-fg-3">{name || 'dosya seçilmedi'}</span>
    </div>
  );
}

/** Lastik seçimi: paketteki dosyalar ya da yükleme. */
function TirePicker({ value, onChange, allowNone }: { value: TireChoice | null; onChange: (t: TireChoice | null) => void; allowNone?: boolean }) {
  const st = useStore();
  const [tires, setTires] = useState<TireInfo[]>([]);
  const [mode, setMode] = useState<'builtin' | 'upload' | 'none'>(allowNone ? 'none' : 'builtin');
  useEffect(() => {
    void st.workspace?.tires().then((t) => {
      setTires(t);
      if (!allowNone && t[0] && !value) onChange({ builtin: t[0].name });
    });
  }, []);
  const builtin = value && 'builtin' in value ? value.builtin : '';
  return (
    <div className="space-y-2">
      <Select
        value={mode}
        onChange={(e) => {
          const m = e.target.value as typeof mode;
          setMode(m);
          onChange(m === 'builtin' && tires[0] ? { builtin: tires[0].name } : null);
        }}
        className="w-full"
        aria-label="Lastik kaynağı"
      >
        {allowNone && <option value="none">Lastik dosyası yok (sonra eklerim)</option>}
        <option value="builtin">Paketteki dosya</option>
        <option value="upload">Bilgisayardan .tir yükle</option>
      </Select>
      {mode === 'builtin' && (
        <Select value={builtin} onChange={(e) => onChange({ builtin: e.target.value })} className="w-full" aria-label="Paketteki lastik">
          {tires.map((t) => (
            <option key={t.name} value={t.name}>
              {t.description || t.name}
            </option>
          ))}
        </Select>
      )}
      {mode === 'upload' && <FilePick accept=".tir" label=".tir seç" onText={(name, text) => onChange({ name, text })} />}
    </div>
  );
}

function ImportDialog({ onClose, onDone }: { onClose: () => void; onDone: DoneFn }) {
  const st = useStore();
  const [data, setData] = useState<unknown>(null);
  const [parseErr, setParseErr] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [tire, setTire] = useState<TireChoice | null>(null);
  const [author, setAuthor, saveAuthor] = useAuthor();
  const ok = !!data && name.trim().length > 0 && author.trim().length > 0;
  const s = useSubmit(async () => {
    saveAuthor();
    const r = await st.workspace!.importGatevd({ name: name.trim(), author: author.trim(), gatevd: data, tire });
    const w = r.report.warnings.length ? ` Uyarı: ${r.report.warnings.join(' ')}` : '';
    await onDone(`"${r.name}" içe aktarıldı: ${r.report.mapped} değer eşlendi, ${r.report.unmapped} ham değer saklandı.${w}`, { open: r.path });
    go('overview');
  });
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title="Gate VD'den içe aktar"
      description="Gate VD'nin dışa aktardığı proje JSON dosyası. Değerler SI'ya çevrilir, kaynağı 'İçe aktarılmış' olarak işaretlenir; ilk revizyon olur."
      footer={<Footer onClose={onClose} ok={ok} busy={s.busy} label="İçe aktar" run={s.go} />}
    >
      <div className="space-y-3">
        <Field label="Gate VD proje dosyası (.json)">
          <FilePick
            accept=".json,application/json"
            label="JSON seç"
            onText={(fname, text) => {
              try {
                const d = JSON.parse(text) as Record<string, unknown>;
                setData(d);
                setParseErr(null);
                if (!name) setName(String(d.name ?? d.car ?? fname.replace(/\.json$/i, '')));
              } catch {
                setData(null);
                setParseErr(`${fname} geçerli bir JSON değil.`);
              }
            }}
          />
        </Field>
        <Field label="Proje adı">
          <Input value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Lastik modeli (MF 6.1 .tir)" hint="Gate VD projesi MF 6.1 kullanıyorsa gerekli; yoksa denge modülleri çalışmaz.">
          <TirePicker value={tire} onChange={setTire} allowNone />
        </Field>
        <Field label="Yapan">
          <Input value={author} onChange={(e) => setAuthor(e.target.value)} />
        </Field>
        <ErrorLine err={parseErr ?? s.err} />
      </div>
    </Dialog>
  );
}

function TireDialog({ p, onClose, onDone }: { p: ProjectInfo; onClose: () => void; onDone: DoneFn }) {
  const st = useStore();
  const [tire, setTire] = useState<TireChoice | null>(null);
  const [author, setAuthor, saveAuthor] = useAuthor();
  const s = useSubmit(async (unlock) => {
    saveAuthor();
    const r = await st.workspace!.addTire(p.path, author.trim(), tire!, unlock);
    await onDone(`Lastik dosyası "${p.name}" projesine eklendi ve atandı (revizyon ${r.revision}).`, { touched: p.path });
  });
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={`Lastik dosyası: ${p.name}`}
      description="Dosya projeye kopyalanır (sha256 ile kilitlenir) ve lastik modeli parametresi ona bağlanır. Dosya MF 6.1 olarak okunamazsa reddedilir."
      footer={<Footer onClose={onClose} ok={!!tire && author.trim().length > 0 && !s.blocked} busy={s.busy} label="Ekle ve ata" run={s.go} />}
    >
      <div className="space-y-3">
        <TirePicker value={tire} onChange={setTire} />
        <Field label="Yapan">
          <Input value={author} onChange={(e) => setAuthor(e.target.value)} />
        </Field>
        {s.consent}
        <ErrorLine err={s.err} />
      </div>
    </Dialog>
  );
}

function PlaceholderDialog({ p, onClose, onDone }: { p: ProjectInfo; onClose: () => void; onDone: DoneFn }) {
  const st = useStore();
  const [sets, setSets] = useState<PlaceholderSet[]>([]);
  const [sel, setSel] = useState('');
  const [author, setAuthor, saveAuthor] = useAuthor();
  useEffect(() => {
    void st.workspace?.placeholderSets().then((x) => {
      setSets(x);
      if (x[0]) setSel(x[0].id);
    });
  }, []);
  const cur = sets.find((x) => x.id === sel);
  const s = useSubmit(async (unlock) => {
    saveAuthor();
    const r = await st.workspace!.fillPlaceholders(p.path, sel, author.trim(), unlock);
    await onDone(
      r.added.length
        ? `${r.added.length} parametre yer tutucuyla dolduruldu; ${r.kept.length} parametre zaten vardı, dokunulmadı.`
        : `Doldurulacak eksik parametre yoktu (${r.kept.length} parametre zaten girilmiş).`,
      { touched: p.path },
    );
  });
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={`Yer tutucu: ${p.name}`}
      description="Yalnız eksik parametreler doldurulur, girilmiş değerin üzerine yazılmaz. Bu değerlere dayanan her sonuç 'Geçici' işaretlenir."
      footer={<Footer onClose={onClose} ok={!!sel && author.trim().length > 0 && !s.blocked} busy={s.busy} label="Doldur" run={s.go} />}
    >
      <div className="space-y-3">
        <Field label="Set">
          <Select value={sel} onChange={(e) => setSel(e.target.value)} className="w-full">
            {sets.map((x) => (
              <option key={x.id} value={x.id}>
                {x.name} ({x.params.length} parametre)
              </option>
            ))}
          </Select>
        </Field>
        {cur && <Note>{cur.note}</Note>}
        <Field label="Yapan">
          <Input value={author} onChange={(e) => setAuthor(e.target.value)} />
        </Field>
        {s.consent}
        <ErrorLine err={s.err} />
      </div>
    </Dialog>
  );
}

function Note({ children }: { children: ReactNode }) {
  return <div className="rounded-lg bg-panel-2 px-3 py-2 text-xs leading-relaxed text-fg-2">{children}</div>;
}
