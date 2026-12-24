import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import App from '../App';
import { snapshotBackend, type Backend } from '../lib/api';
import { nf } from '../lib/format';
import { StoreProvider } from '../lib/store';
import type { MechView, Snapshot } from '../lib/types';
import snap from './fs07c_snapshot.json';

const SNAP = snap as unknown as Snapshot;
afterEach(() => {
  cleanup();
  window.location.hash = '';
});

const stat = (label: string) => screen.getByText(label).parentElement!;

describe('mekanizma sayfası (K-023)', () => {
  it('önizlemede şablonu, serbestliği ve yerleşik çözücüyle farkı gösterir', async () => {
    window.location.hash = '#/mechanism?axle=front';
    render(
      <StoreProvider backend={snapshotBackend({ fs_engineering: SNAP })}>
        <App />
      </StoreProvider>,
    );
    await screen.findByText('Serbestlik analizi');
    expect(stat('Gerçek serbestlik')).toHaveTextContent('2');
    expect(stat('Gereksiz kısıt')).toHaveTextContent('0');
    expect(screen.getByText('Tutarlı')).toBeInTheDocument();
    expect(screen.getByText('Sert noktalardan şablon (kaydedilmedi)')).toBeInTheDocument();
    // önizleme salt okunur: düzenleme alanı yok
    expect(screen.queryByRole('button', { name: 'Joint ekle' })).toBeNull();
    expect(screen.getByText('pushrod')).toBeInTheDocument();
    expect(await screen.findByText(/Yerleşik çözücüden fark/)).toBeInTheDocument();
    // yükler (K-024): varsayılan tümsek; yerleşik bağlantı yükleriyle aynı
    const loads = (await screen.findByText('Yükler: joint reaksiyonları')).closest('div.rounded-xl, section, [class*="rounded"]')!;
    expect(await screen.findByText(/Yerleşik bağlantı yükleriyle aynı/)).toBeInTheDocument();
    const table = screen.getByRole('table', { name: /Jointler/ });
    expect(within(table).getByText('Yay-damper')).toBeInTheDocument();
    expect(within(table).getByText('Pushrod')).toBeInTheDocument();
    fireEvent.click(within(screen.getByRole('group', { name: 'Yük durumu' })).getByRole('button', { name: 'Viraj' }));
    expect(await screen.findByText(/Viraj \(dış teker\): temas kuvveti/)).toBeInTheDocument();
    expect(loads).toBeTruthy();
  });

  it('joint düzenlemesi taslak olarak sunucuda denetlenir, kaydetme sebep ister', async () => {
    const base = snapshotBackend({ fs_engineering: SNAP });
    const front = SNAP.mechanism!.front;
    const locked: MechView = {
      ...front,
      draft: true,
      analysis: { ...front.analysis!, dof: 0, messages: ['Sürücü sayısı (2) serbestlikten (0) fazla: mekanizma aşırı sürülmüş'] },
    };
    const check = vi.fn(async () => locked);
    const save = vi.fn(async () => ({ changed: true, revision: 99, view: { ...front, stored: true } }));
    const backend: Backend = { ...base, mode: 'live', mechanismCheck: check, mechanismSave: save };
    window.location.hash = '#/mechanism?axle=front';
    render(
      <StoreProvider backend={backend}>
        <App />
      </StoreProvider>,
    );
    await screen.findByText('Serbestlik analizi');
    fireEvent.change(screen.getByLabelText('Alt rotil tipi'), { target: { value: 'revolute' } });
    await waitFor(() => expect(check).toHaveBeenCalled());
    const sent = (check.mock.calls[0] as unknown as [string, string, { joints: { id: string; type: string; axis: unknown }[] }])[2];
    const j = sent.joints.find((x) => x.id === 'lower_ball_joint')!;
    expect(j.type).toBe('revolute');
    expect(j.axis).not.toBeNull(); // döner joint için eksen otomatik verildi
    expect(await screen.findByText(/aşırı sürülmüş/)).toBeInTheDocument();
    expect(stat('Gerçek serbestlik')).toHaveTextContent('0');
    fireEvent.click(screen.getByRole('button', { name: 'Kaydet' }));
    const dlg = await screen.findByRole('dialog');
    const ok = within(dlg).getByRole('button', { name: 'Kaydet' });
    expect(ok).toBeDisabled();
    fireEvent.change(within(dlg).getByPlaceholderText(/pushrod/), { target: { value: 'Rotil deneme' } });
    fireEvent.change(within(dlg).getAllByRole('textbox')[1], { target: { value: 'Test' } });
    fireEvent.click(ok);
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect((save.mock.calls[0] as unknown as unknown[])[2]).toBe('Rotil deneme');
  });

  it('esneklik: önizlemede yer tutucu sertliklerle sonuç; canlıda yer tutucu ekleme taslağa girer', async () => {
    window.location.hash = '#/mechanism?axle=front';
    render(
      <StoreProvider backend={snapshotBackend({ fs_engineering: SNAP })}>
        <App />
      </StoreProvider>,
    );
    await screen.findByText('Esneklik (compliance)');
    const r = SNAP.mechanism_compliance!.front.results.cornering;
    const toe = (r.wheel_delta.toe! * 180) / Math.PI;
    expect(await screen.findByText(`${nf(toe, 3)}°`)).toBeInTheDocument();
    expect(screen.getAllByText('Yer tutucu sertlik').length).toBeGreaterThan(0);
    cleanup();

    const base = snapshotBackend({ fs_engineering: SNAP });
    const withStiff = SNAP.mechanism_compliance!.front.mechanism;
    const ph = vi.fn(async () => withStiff);
    const check = vi.fn(async () => ({ ...SNAP.mechanism!.front, draft: true, mechanism: withStiff }));
    const backend: Backend = { ...base, mode: 'live', mechanismStiffnessPlaceholders: ph, mechanismCheck: check };
    render(
      <StoreProvider backend={backend}>
        <App />
      </StoreProvider>,
    );
    await screen.findByText('Esneklik (compliance)');
    fireEvent.click(screen.getByRole('button', { name: 'Yer tutucu sertlik ekle' }));
    await waitFor(() => expect(ph).toHaveBeenCalled());
    await waitFor(() => expect(check).toHaveBeenCalled());
    expect(await screen.findByText(/kaydedilmemiş düzenleme var/)).toBeInTheDocument();
    // radyal sertlik N/mm gösterilir: 2e7 N/m = 20000 N/mm
    const inp = screen.getByLabelText('Alt salıncak – şasi Radyal') as HTMLInputElement;
    expect(inp.value).toBe('20000');
  });
});
