import type { Basis, Source, Status, Validation } from './types';

export const nf = (x: number | null | undefined, digits = 4): string => {
  if (x === null || x === undefined || !Number.isFinite(x)) return '—';
  const a = Math.abs(x);
  if (a !== 0 && (a >= 1e6 || a < 1e-3)) return x.toExponential(2).replace('.', ',');
  return x.toLocaleString('tr-TR', { maximumSignificantDigits: digits });
};

/** Seçenekli parametrelerin Türkçe adları (bilinmeyen seçenek olduğu gibi gösterilir). */
export const CHOICE_LABEL: Record<string, string> = {
  upright: 'Upright',
  lower_arm: 'Alt salıncak',
  upper_arm: 'Üst salıncak',
};

export const fmtValue = (v: number | number[] | string | null | undefined, digits = 4): string => {
  if (Array.isArray(v)) return `(${v.map((x) => nf(x, digits)).join('; ')})`;
  if (typeof v === 'string') return CHOICE_LABEL[v] ?? v;
  return nf(v ?? null, digits);
};

export const STATUS: Record<Status, { label: string; tone: string }> = {
  pass: { label: 'Geçti', tone: 'pass' },
  info: { label: 'Bilgi', tone: 'info' },
  warn: { label: 'Uyarı', tone: 'warn' },
  fail: { label: 'Kaldı', tone: 'fail' },
  not_applicable: { label: 'Uygulanmaz', tone: 'muted' },
  not_evaluated: { label: 'Değerlendirilemedi', tone: 'ne' },
};

export const STATUS_ORDER: Status[] = ['fail', 'not_evaluated', 'warn', 'info', 'pass', 'not_applicable'];
const RANK: Record<Status, number> = { pass: 0, not_applicable: 0, info: 1, warn: 2, not_evaluated: 3, fail: 4 };
export const worst = (s: Status[]): Status => s.reduce<Status>((a, b) => (RANK[b] > RANK[a] ? b : a), 'pass');

export const BASIS: Record<Basis, string> = {
  fs_rule: 'FS kuralı',
  design_target: 'Tasarım hedefi',
  literature: 'Kaynak',
  rule_of_thumb: 'Başlangıç kuralı',
  consistency: 'Tutarlılık',
};

export const SOURCE: Record<Source, string> = {
  measured: 'Ölçülmüş',
  calculated: 'Hesaplanmış',
  estimated: 'Tahmini',
  design_target: 'Tasarım hedefi',
  imported: 'İçe aktarılmış',
  placeholder: 'Yer tutucu',
};

export const VALIDATION: Record<Validation, string> = {
  unverified: 'Doğrulanmamış',
  reference_verified: 'Referansla',
  independent_software_verified: 'Bağımsız yazılımla',
  experimentally_verified: 'Deneysel',
};

export const MODULE_STATUS: Record<string, { label: string; tone: string }> = {
  success: { label: 'Başarılı', tone: 'pass' },
  warning: { label: 'Uyarılı', tone: 'warn' },
  failed: { label: 'Hata', tone: 'fail' },
  blocked: { label: 'Bloke', tone: 'ne' },
};

export const GATES: { dept: string; gates: { id: string; name: string }[] }[] = [
  {
    dept: 'Araç dinamiği',
    gates: [
      { id: 'V0', name: 'Hedefler' },
      { id: 'V1', name: 'Paket' },
      { id: 'V2', name: 'Lastik' },
      { id: 'V3', name: 'Denge' },
      { id: 'V4', name: 'Yalpa geometrisi' },
      { id: 'V5', name: 'Yay, ARB, kamber' },
      { id: 'V6', name: 'Direksiyon hedefleri' },
      { id: 'V7', name: 'Teker geometrisi' },
      { id: 'V8', name: 'Direksiyon mekanizması' },
      { id: 'V9', name: 'Sert noktalar' },
    ],
  },
  {
    dept: 'Şasi',
    gates: [
      { id: 'S1', name: 'Kütle bütçesi' },
      { id: 'S2', name: 'Burulma' },
      { id: 'S3', name: 'Fren' },
    ],
  },
  {
    dept: 'Aero',
    gates: [
      { id: 'A1', name: 'Aero denge' },
      { id: 'A2', name: 'Paket ve verim' },
    ],
  },
  {
    dept: 'Güç aktarma',
    gates: [
      { id: 'P1', name: 'Motor' },
      { id: 'P2', name: 'Performans' },
      { id: 'P3', name: 'Dayanıklılık' },
    ],
  },
];

export const GATE_NAME: Record<string, string> = Object.fromEntries(
  GATES.flatMap((d) => d.gates.map((g) => [g.id, g.name])),
);
