/**
 * Sert noktaların tablo olarak alışverişi: CAD/Excel'den yapıştırılan satırları parametrelere eşler, mevcut noktaları
 * CSV şablonu olarak verir. Değerler gösterim biriminde (mm). Saf fonksiyonlar; arayüzden bağımsız test edilir.
 *
 * Kabul edilen satır: `ad ; x ; y ; z` (ayırıcı sekme, noktalı virgül, virgül ya da boşluk). Ad parametre kimliği
 * (`hardpoints.front_lower_ball_joint`), öneksiz kimlik (`front_lower_ball_joint`) ya da arayüzdeki adı
 * (`Ön alt rotil (dış)`) olabilir; büyük/küçük harf ve baştaki/sondaki boşluk önemsiz. Ayırıcı virgül değilse ondalık
 * virgül kabul edilir (Türkçe Excel). `#` ile başlayan, boş ve x/y/z'si boş satırlar atlanır; ilk satır sayı değilse
 * başlık sayılır.
 */
import type { ParamRow } from './types';

export interface PasteRow {
  line: number;
  id: string;
  name: string;
  value: number[];
  previous: number[] | null;
}

export interface PasteError {
  line: number;
  text: string;
  reason: string;
}

export interface PasteResult {
  rows: PasteRow[];
  errors: PasteError[];
}

const norm = (s: string) => s.trim().toLocaleLowerCase('tr').replace(/\s+/g, ' ');

function splitLine(line: string): { cells: string[]; decimalComma: boolean } {
  if (line.includes('\t')) return { cells: line.split('\t'), decimalComma: true };
  if (line.includes(';')) return { cells: line.split(';'), decimalComma: true };
  // virgülle ayrılmış: en az 3 virgül varsa ayırıcıdır (ad, x, y, z)
  if ((line.match(/,/g) ?? []).length >= 3) return { cells: line.split(','), decimalComma: false };
  // boşlukla ayrılmış: son üç sözcük sayı, kalanı ad
  const parts = line.trim().split(/\s+/);
  if (parts.length >= 4) return { cells: [parts.slice(0, -3).join(' '), ...parts.slice(-3)], decimalComma: true };
  return { cells: [line], decimalComma: false };
}

function num(s: string, decimalComma: boolean): number | null {
  let t = s.trim().replace(/\s/g, '');
  if (decimalComma) t = t.replace(',', '.');
  if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(t)) return null;
  return Number(t);
}

/** Yapıştırılan metni sert nokta parametrelerine (yalnız `kind === 'vector3'` ve grup `hardpoints`) eşler. */
export function parseHardpointTable(text: string, params: ParamRow[]): PasteResult {
  const hp = params.filter((p) => p.group === 'hardpoints' && p.kind === 'vector3');
  const byKey = new Map<string, ParamRow>();
  for (const p of hp) {
    byKey.set(norm(p.id), p);
    byKey.set(norm(p.id.replace(/^hardpoints\./, '')), p);
    byKey.set(norm(p.name), p);
  }
  const rows: PasteRow[] = [];
  const errors: PasteError[] = [];
  const seen = new Map<string, number>();
  let first = true;
  text.split(/\r?\n/).forEach((raw, k) => {
    const line = k + 1;
    const t = raw.replace(/^\uFEFF/, '');
    if (!t.trim() || t.trim().startsWith('#')) return;
    const { cells, decimalComma } = splitLine(t);
    const wasFirst = first;
    first = false;
    if (cells.length < 4) {
      errors.push({ line, text: t, reason: 'Dört sütun bekleniyordu: ad, x, y, z' });
      return;
    }
    // ad sütununu bul: dört sütundan fazlaysa (ör. şablondaki "kimlik; ad; x; y; z") ilk eşleşeni al
    if (cells.slice(-3).every((c) => !c.trim())) return; // şablonda boş bırakılmış nokta
    const nums = cells.slice(-3).map((c) => num(c, decimalComma));
    const names = cells.slice(0, -3);
    if (nums.some((v) => v === null)) {
      if (wasFirst) return; // başlık satırı
      errors.push({ line, text: t, reason: 'x, y, z sayı değil' });
      return;
    }
    const p = names.map((n) => byKey.get(norm(n))).find(Boolean);
    if (!p) {
      errors.push({ line, text: t, reason: `Bilinmeyen nokta: "${names.join(' ').trim()}"` });
      return;
    }
    if (seen.has(p.id)) {
      errors.push({ line, text: t, reason: `${p.name} ${seen.get(p.id)}. satırda da var` });
      return;
    }
    seen.set(p.id, line);
    const prev = Array.isArray(p.display_value) ? p.display_value : null;
    rows.push({ line, id: p.id, name: p.name, value: nums as number[], previous: prev });
  });
  return { rows, errors };
}

/** Mevcut sert noktalar CSV şablonu (Türkçe Excel: `;` ayırıcı, ondalık virgül, UTF-8 BOM). Girilmemişler boş. */
export function hardpointCsv(params: ParamRow[]): string {
  const f = (v: number) => String(Math.round(v * 1e4) / 1e4).replace('.', ',');
  const lines = ['kimlik;ad;x_mm;y_mm;z_mm'];
  for (const p of params.filter((q) => q.group === 'hardpoints' && q.kind === 'vector3')) {
    const v = Array.isArray(p.display_value) ? p.display_value : null;
    lines.push([p.id, p.name, ...(v ? v.map(f) : ['', '', ''])].join(';'));
  }
  return '\uFEFF' + lines.join('\r\n') + '\r\n';
}
