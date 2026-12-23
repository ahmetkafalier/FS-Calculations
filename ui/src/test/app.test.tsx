import '@testing-library/jest-dom/vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup } from '@testing-library/react';

import App from '../App';
import { snapshotBackend, type Backend } from '../lib/api';
import { nf, worst } from '../lib/format';
import { StoreProvider } from '../lib/store';
import type { Snapshot } from '../lib/types';
import snap from './fs07c_snapshot.json';

const SNAP = snap as unknown as Snapshot;
afterEach(() => {
  cleanup();
  window.location.hash = '';
});

describe('biçim yardımcıları', () => {
  it('Türkçe sayı biçimi ve en kötü durum', () => {
    expect(nf(1234.5678)).toBe('1.235');
    expect(nf(-0.0634)).toBe('-0,0634');
    expect(nf(null)).toBe('—');
    expect(worst(['pass', 'warn', 'info'])).toBe('warn');
    expect(worst(['pass', 'not_evaluated', 'warn'])).toBe('not_evaluated');
    expect(worst(['fail', 'not_evaluated'])).toBe('fail');
  });
});

function mount(backend: Backend) {
  return render(
    <StoreProvider backend={backend}>
      <App />
    </StoreProvider>,
  );
}

describe('önizleme modu', () => {
  it('genel bakış gereksinim sayılarını ve gate durumunu gösterir', async () => {
    mount(snapshotBackend({ fs_engineering: SNAP }));
    await screen.findByText('Gate durumu');
    const pass = SNAP.requirements.counts.pass;
    expect(screen.getAllByText(String(pass)).length).toBeGreaterThan(0);
    expect(screen.getByTitle(/V6 · Direksiyon hedefleri/)).toHaveTextContent('1/2 geçti');
    expect(screen.getByText(/Önizleme: FS07C/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Analizi çalıştır/ })).toBeDisabled();
  });

  it('yer tutucuları ve geçici sonuçları açıkça gösterir', async () => {
    mount(snapshotBackend({ fs_engineering: SNAP }));
    expect(await screen.findByText(/10 parametre yer tutucu; 6 gereksinim sonucu geçici/)).toBeInTheDocument();
    expect(screen.getByTitle(/V9 · Sert noktalar/)).toHaveTextContent('6 geçici');
    act(() => {
      window.location.hash = '#/requirements?gate=V9';
    });
    await screen.findByText(/Arka bump steer/);
    expect(screen.getAllByText('Geçici').length).toBe(6);
  });

  it('parametreler salt okunur', async () => {
    window.location.hash = '#/parameters';
    mount(snapshotBackend({ fs_engineering: SNAP }));
    const btn = await screen.findByRole('button', { name: 'Hedef ön LLTD değiştir' });
    expect(btn).toBeDisabled();
  });
});

describe('canlı mod', () => {
  it('bekleyen değişiklik tek revizyon olarak sebebiyle gönderilir', async () => {
    const base = snapshotBackend({ fs_engineering: SNAP });
    const apply = vi.fn(async () => 2);
    const backend: Backend = { ...base, mode: 'live', applyChanges: apply };
    window.location.hash = '#/parameters?id=targets.lltd_front';
    mount(backend);
    fireEvent.click(await screen.findByRole('button', { name: 'Hedef ön LLTD değiştir' }));
    const dlg = await screen.findByRole('dialog');
    const input = within(dlg).getByDisplayValue('52');
    fireEvent.change(input, { target: { value: '200' } });
    expect(within(dlg).getByText('Aralık dışında.')).toBeInTheDocument();
    expect(within(dlg).getByRole('button', { name: 'Bekleyenlere ekle' })).toBeDisabled();
    fireEvent.change(input, { target: { value: '50,5' } });
    fireEvent.click(within(dlg).getByRole('button', { name: 'Bekleyenlere ekle' }));
    await screen.findByText(/1 bekleyen değişiklik/);
    fireEvent.click(screen.getByRole('button', { name: 'Kaydet ve hesapla' }));
    const d2 = await screen.findByRole('dialog');
    const save = within(d2).getByRole('button', { name: 'Kaydet ve hesapla' });
    expect(save).toBeDisabled(); // sebep zorunlu
    fireEvent.change(within(d2).getByPlaceholderText(/frenle giriş/), { target: { value: 'LLTD denemesi' } });
    fireEvent.change(within(d2).getAllByRole('textbox')[1], { target: { value: 'Ahmet' } });
    await act(async () => fireEvent.click(save));
    await waitFor(() => expect(apply).toHaveBeenCalledTimes(1));
    const [reason, author, scope, changes] = apply.mock.calls[0] as unknown as [string, string, string, { id: string; value: number; unit: string }[]];
    expect(scope).toBe('base');
    expect(reason).toBe('LLTD denemesi');
    expect(author).toBe('Ahmet');
    expect(changes).toEqual([expect.objectContaining({ id: 'targets.lltd_front', value: 50.5, unit: 'percent' })]);
  });
});

describe('senaryo karşılaştırma', () => {
  it('önizlemede kaydedilmiş karşılaştırmayı süzerek gösterir', async () => {
    window.location.hash = '#/compare';
    mount(snapshotBackend({ fs_engineering: SNAP }));
    await screen.findByText('Parametre farkları');
    // dört senaryo seçili; LLTD %55 limit dengesi bandında kalıyor
    const row = (await screen.findByText('Limit dengesi hedef bandında')).closest('tr')!;
    expect(within(row).getAllByText('Kaldı')).toHaveLength(1);
    expect(screen.getByText('Hedef ön LLTD')).toBeInTheDocument();
    // LLTD %55'i seçimden çıkar: bant ihlali tablodan düşer
    fireEvent.click(screen.getByRole('button', { name: /LLTD %55/ }));
    await waitFor(() => expect(screen.queryByText('Limit dengesi hedef bandında')).not.toBeInTheDocument());
  });

  it('senaryo farkını temele döndürme bekleyenlere kaldırma olarak girer', async () => {
    const base = snapshotBackend({ fs_engineering: SNAP });
    const rows = SNAP.parameters.map((p) =>
      p.id === 'targets.lltd_front' ? { ...p, overridden: true, display_value: 48, base_display_value: 52 } : p,
    );
    const apply = vi.fn(async () => 3);
    const backend: Backend = { ...base, mode: 'live', parameters: async () => rows, applyChanges: apply };
    window.location.hash = '#/parameters?id=targets.lltd_front';
    mount(backend);
    expect(await screen.findByText(/temel: 52/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Hedef ön LLTD temele dön' }));
    expect(await screen.findByText('temel değere dön')).toBeInTheDocument();
  });
});

describe('öneri motoru', () => {
  it('önizlemede kaydedilmiş öneriyi ve taramayı gösterir', async () => {
    window.location.hash = '#/requirements?id=vd.steering_wheel_angle_realized';
    mount(snapshotBackend({ fs_engineering: SNAP }));
    fireEvent.click(await screen.findByRole('button', { name: /Çözüm öner/ }));
    expect(await screen.findByText(/Pinyon devri başına kremayer yolu/)).toBeInTheDocument();
    expect(screen.getByText(/Kötüleşen/)).toBeInTheDocument();
    cleanup();
    window.location.hash = '#/parameters?id=targets.lltd_front&sweep=targets.lltd_front';
    mount(snapshotBackend({ fs_engineering: SNAP }));
    expect(await screen.findByText('Etki analizi: Hedef ön LLTD')).toBeInTheDocument();
    expect(await screen.findByText('Hepsi geçiyor')).toBeInTheDocument();
    expect(screen.getByText(/Limit dengesi hedef bandında/)).toBeInTheDocument();
  });
});
