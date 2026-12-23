import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import App from '../App';
import { snapshotBackend, type Backend } from '../lib/api';
import { nf } from '../lib/format';
import { hardpointCsv, parseHardpointTable } from '../lib/hardpointTable';
import { StoreProvider } from '../lib/store';
import type { ParamRow, Snapshot } from '../lib/types';
import snap from './fs07c_snapshot.json';

const SNAP = snap as unknown as Snapshot;
const PARAMS = SNAP.parameters as ParamRow[];
afterEach(() => {
  cleanup();
  window.location.hash = '';
});

describe('sert nokta tablosu', () => {
  it('kimlik, öneksiz kimlik ve Türkçe adla eşler; ayırıcı ve ondalık virgülü tanır', () => {
    const t = [
      'nokta\tx\ty\tz', // başlık
      'hardpoints.rear_lower_ball_joint\t-1535,5\t585\t118',
      'rear_upper_ball_joint; -1530 ; 560 ; 305',
      'Ön alt rotil (dış),7.5,591.5,121',
      '  # yorum',
      '',
      'rear pushrod outer -1 2 3', // bilinmeyen
      'rear_lower_ball_joint;1;2;3', // tekrar
      'rear_toe_link_outer;a;2;3',
    ].join('\n');
    const r = parseHardpointTable(t, PARAMS);
    expect(r.rows.map((x) => x.id)).toEqual([
      'hardpoints.rear_lower_ball_joint',
      'hardpoints.rear_upper_ball_joint',
      'hardpoints.front_lower_ball_joint',
    ]);
    expect(r.rows[0].value).toEqual([-1535.5, 585, 118]);
    expect(r.rows[2].previous).toEqual([7.5, 591.5, 120]);
    expect(r.errors.map((e) => e.line)).toEqual([7, 8, 9]);
    expect(r.errors[0].reason).toMatch(/Bilinmeyen nokta/);
    expect(r.errors[1].reason).toMatch(/2\. satırda da var/);
    expect(r.errors[2].reason).toMatch(/sayı değil/);
  });

  it('indirilen CSV şablonu aynı değerlerle geri okunur; boş bırakılan satırlar atlanır', () => {
    const csv = hardpointCsv(PARAMS);
    expect(csv.startsWith('\uFEFFkimlik;ad;x_mm;y_mm;z_mm\r\n')).toBe(true);
    const r = parseHardpointTable(csv, PARAMS);
    expect(r.errors).toEqual([]);
    expect(r.rows).toHaveLength(28);
    // şablon 4 ondalık mm yazar: değerler 1e-4 mm içinde aynı (önizleme bunu 'aynı' sayar)
    for (const x of r.rows) x.value.forEach((v, k) => expect(v).toBeCloseTo(x.previous![k], 4));
    const blank = csv.replace(/(hardpoints\.rear_lower_ball_joint;[^;]*);[^;]*;[^;]*;[^\r]*/, '$1;;;');
    expect(parseHardpointTable(blank, PARAMS).rows).toHaveLength(27);
  });
});

describe('3B kart', () => {
  it('yük durumu seçilince eleman kuvvetleri tablosu ve işaret açıklaması görünür', async () => {
    window.location.hash = '#/gates?gate=V9';
    render(
      <StoreProvider backend={snapshotBackend({ fs_engineering: SNAP })}>
        <App />
      </StoreProvider>,
    );
    await screen.findByText('3B görünüm: sert noktalar');
    fireEvent.click(screen.getByRole('button', { name: 'Tümsek' }));
    const table = screen.getByRole('table', { name: /Tümsek.*eleman eksenel kuvvetleri/ });
    const push = within(table).getByText('Pushrod').closest('tr')!;
    const f = SNAP.poses!.front.loads!.forces.bump.pushrod;
    expect(f).toBeLessThan(0);
    expect(push).toHaveTextContent(nf(f, 4));
    expect(within(table).getAllByText('(geçici)')).toHaveLength(2); // ön: yer tutucu rocker, arka: köşe + rocker
    // yay-damper = pushrod × rocker kuvvet oranı (K-021)
    const damper = within(table).getByText('Yay-damper (rocker oranıyla)').closest('tr')!;
    const k = SNAP.poses!.front.rocker!.force_ratio!;
    expect(damper).toHaveTextContent(nf(k * f, 4));
    const info = screen.getAllByText('Ön köşe').find((el) => el.tagName === 'SPAN')!;
    expect(info.parentElement).toHaveTextContent(/MR 0,72/);
    expect(screen.getByLabelText('Tekerlek yolu')).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Gösterme' }));
    expect(screen.queryByRole('table', { name: /eleman eksenel/ })).toBeNull();
    // önizleme modunda yapıştırma yok, şablon var
    expect(screen.queryByRole('button', { name: 'Tablodan yapıştır' })).toBeNull();
    expect(screen.getByRole('button', { name: 'CSV şablonu' })).toBeInTheDocument();
  });

  it('tablodan yapıştırılan noktalar bekleyen değişikliklere girer', async () => {
    const base = snapshotBackend({ fs_engineering: SNAP });
    const backend: Backend = { ...base, mode: 'live', applyChanges: vi.fn(async () => 2) };
    window.location.hash = '#/gates?gate=V9';
    render(
      <StoreProvider backend={backend}>
        <App />
      </StoreProvider>,
    );
    fireEvent.click(await screen.findByRole('button', { name: 'Tablodan yapıştır' }));
    const dlg = await screen.findByRole('dialog');
    fireEvent.change(within(dlg).getByLabelText('Yapıştırılan tablo'), {
      target: { value: 'rear_lower_ball_joint;-1535;585;118\nrear_upper_ball_joint;-1530;560;305\nfoo;1;2;3' },
    });
    expect(within(dlg).getByText('1 satır alınmadı')).toBeInTheDocument();
    expect(within(dlg).getAllByText('yer tutucu')).toHaveLength(2);
    fireEvent.click(within(dlg).getByRole('button', { name: /2 noktayı bekleyenlere ekle/ }));
    expect(await screen.findByText('2 bekleyen değişiklik henüz kaydedilmedi.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Kaydetmeye git' }));
    expect(await screen.findByRole('button', { name: 'Kaydet ve hesapla' })).toBeInTheDocument();
  });
});

describe('pushrod bağlantısı (K-022)', () => {
  it('seçenekli parametre Türkçe gösterilir ve listeden değiştirilir', async () => {
    const base = snapshotBackend({ fs_engineering: SNAP });
    const backend: Backend = { ...base, mode: 'live', applyChanges: vi.fn(async () => 2) };
    window.location.hash = '#/parameters?group=hardpoints';
    render(
      <StoreProvider backend={backend}>
        <App />
      </StoreProvider>,
    );
    const row = (await screen.findByText('Ön pushrod dış ucu bağlantısı')).closest('tr')!;
    expect(row).toHaveTextContent('Alt salıncak');
    fireEvent.click(within(row).getByRole('button', { name: 'Ön pushrod dış ucu bağlantısı değiştir' }));
    const dlg = await screen.findByRole('dialog');
    const add = within(dlg).getByRole('button', { name: 'Bekleyenlere ekle' });
    expect(add).toBeDisabled(); // aynı değer
    fireEvent.change(within(dlg).getByLabelText('Değer'), { target: { value: 'upper_arm' } });
    expect(add).toBeEnabled();
    fireEvent.click(add);
    expect(await screen.findByText(/1 bekleyen değişiklik/)).toBeInTheDocument();
  });

  it('3B kartı köşe satırında bağlantıyı gösterir', async () => {
    window.location.hash = '#/gates?gate=V9';
    render(
      <StoreProvider backend={snapshotBackend({ fs_engineering: SNAP })}>
        <App />
      </StoreProvider>,
    );
    await screen.findByText('3B görünüm: sert noktalar');
    const info = screen.getAllByText('Ön köşe').find((el) => el.tagName === 'SPAN')!;
    expect(info.parentElement).toHaveTextContent('pushrod: Alt salıncak');
    expect(info.parentElement).not.toHaveTextContent('varsayıldı');
  });
});
