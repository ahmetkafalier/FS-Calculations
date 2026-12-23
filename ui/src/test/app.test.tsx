import '@testing-library/jest-dom/vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup } from '@testing-library/react';

import App from '../App';
import { snapshotBackend, type Backend, type ProjectInfo, type Workspace } from '../lib/api';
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
    expect(await screen.findByText(/18 parametre yer tutucu; 8 gereksinim sonucu geçici/)).toBeInTheDocument();
    expect(screen.getByTitle(/V9 · Sert noktalar/)).toHaveTextContent('8 geçici');
    act(() => {
      window.location.hash = '#/requirements?gate=V9';
    });
    await screen.findByText(/Arka bump steer/);
    expect(screen.getAllByText('Geçici').length).toBe(8); // 6 arka köşe + 2 hareket oranı (K-021)
  });

  it('V9 sayfasında 3B kartı: tekerlek yolu kaydırıcısı ve toe/kamber satırları (WebGL gerekmez)', async () => {
    window.location.hash = '#/gates?gate=V9';
    mount(snapshotBackend({ fs_engineering: SNAP }));
    await screen.findByText('3B görünüm: sert noktalar');
    expect(screen.getByText(/Geçici: ön, arka yer tutucu/)).toBeInTheDocument();
    const slider = screen.getByLabelText('Tekerlek yolu') as HTMLInputElement;
    expect(screen.getByText('0 mm')).toBeInTheDocument();
    fireEvent.change(slider, { target: { value: String(SNAP.poses!.z_mm.length - 1) } });
    expect(screen.getByText('+30 mm')).toBeInTheDocument();
    expect(screen.getAllByText('Ön köşe').find((el) => el.tagName === 'SPAN')!.parentElement).toHaveTextContent(
      /kamber -3,04°/,
    );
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
    // LLTD V3'te; V3 kilitli: kilit açma onayı olmadan kaydedilmez (K-017)
    expect(within(d2).getByText(/Kilitli gate'e dokunuyor: V3/)).toBeInTheDocument();
    expect(save).toBeDisabled();
    fireEvent.click(within(d2).getByLabelText('Kilitleri açarak kaydet'));
    await act(async () => fireEvent.click(save));
    await waitFor(() => expect(apply).toHaveBeenCalledTimes(1));
    const [reason, author, scope, changes, unlock] = apply.mock.calls[0] as unknown as [string, string, string, { id: string; value: number; unit: string }[], boolean];
    expect(unlock).toBe(true);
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

describe('proje yönetimi', () => {
  function fakeWorkspace() {
    const projects: ProjectInfo[] = [
      { path: 'fs07c', name: 'FS07C', revision: 3, parameters: 159, catalog: 159, placeholders: 10, tires: ['tir-x'], scenarios: 4 },
    ];
    const ws: Workspace = {
      projects: vi.fn(async () => projects.slice()),
      createProject: vi.fn(async (b) => {
        const p = { path: 'fs08', name: b.name, revision: 0, parameters: 0, catalog: 159 };
        projects.push(p);
        return p;
      }),
      importGatevd: vi.fn(),
      tires: vi.fn(async () => [{ name: 'a.tir', description: 'Pirelli FSAE Slick' }]),
      placeholderSets: vi.fn(async () => [{ id: 'set', name: 'Arka', note: 'YER TUTUCU', params: ['a', 'b'] }]),
      addTire: vi.fn(async () => ({ revision: 4 })),
      fillPlaceholders: vi.fn(async () => ({ added: ['a'], kept: ['b'], revision: 4 })),
    };
    return ws;
  }

  it('projeleri listeler, yeni proje oluşturur ve yer tutucu doldurur', async () => {
    const ws = fakeWorkspace();
    window.location.hash = '#/projects';
    render(
      <StoreProvider backend={snapshotBackend({ fs_engineering: SNAP })} workspace={ws}>
        <App />
      </StoreProvider>,
    );
    expect(await screen.findByText('10 yer tutucu')).toBeInTheDocument();
    expect(screen.getByText('159/159')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Yeni proje/ }));
    const dlg = await screen.findByRole('dialog');
    const create = within(dlg).getByRole('button', { name: 'Oluştur' });
    expect(create).toBeDisabled();
    fireEvent.change(within(dlg).getByPlaceholderText('Örn. FS08'), { target: { value: 'FS08' } });
    await act(async () => fireEvent.click(create));
    expect(ws.createProject).toHaveBeenCalledWith({ name: 'FS08', vehicle: { season: '', team: 'KOU Formula', class: 'CV' } });
    // yeni proje açılır ve girilmemiş parametrelere gidilir
    await waitFor(() => expect(window.location.hash).toBe('#/parameters?group=missing'));

    window.location.hash = '#/projects';
    fireEvent.click((await screen.findAllByRole('button', { name: /Yer tutucu/ }))[0]);
    const d2 = await screen.findByRole('dialog');
    expect(await within(d2).findByText('YER TUTUCU')).toBeInTheDocument();
    fireEvent.change(within(d2).getAllByRole('textbox').at(-1)!, { target: { value: 'Ahmet' } });
    await act(async () => fireEvent.click(within(d2).getByRole('button', { name: 'Doldur' })));
    expect(ws.fillPlaceholders).toHaveBeenCalledWith('fs07c', 'set', 'Ahmet', false);
    expect(await screen.findByText(/1 parametre yer tutucuyla dolduruldu; 1 parametre zaten vardı/)).toBeInTheDocument();
  });
});

describe('gate akışı', () => {
  it('kilitli gate bağlılarını, yer tutuculu gate engelini gösterir', async () => {
    const base = snapshotBackend({ fs_engineering: SNAP });
    const backend: Backend = { ...base, mode: 'live' };
    window.location.hash = '#/gates?gate=V9';
    mount(backend);
    // V9: arka sert noktalar yer tutucu → geçici sonuçla onay yok
    expect(await screen.findByText(/yer tutucuya dayanıyor/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Kilitle$/ })).toBeNull();
    act(() => {
      window.location.hash = '#/gates?gate=V6';
    });
    expect(await screen.findByText(/Açarsan 3 bağlı gate de açılır \(V7, V8, S3\)/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Kilidi aç/ })).toBeEnabled();
  });
});


describe('takım şifresi', () => {
  it('şifre isteyen sunucuda giriş ekranı, doğru şifreyle projeler', async () => {
    let authed = false;
    const res = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url === 'health') return res({ status: 'ok' });
        if (url === 'auth/status') return res({ enabled: true, authenticated: authed });
        if (url === 'auth/login') {
          const pw = JSON.parse(String(init?.body)).password;
          if (pw !== 'takim') return res({ detail: 'Şifre yanlış' }, 401);
          authed = true;
          return res({ authenticated: true });
        }
        if (url === 'projects') return authed ? res([]) : res({ detail: 'Giriş gerekli' }, 401);
        return res({ detail: 'yok' }, 404);
      }),
    );
    render(
      <StoreProvider>
        <App />
      </StoreProvider>,
    );
    const pw = await screen.findByLabelText('Takım şifresi');
    fireEvent.change(pw, { target: { value: 'yanlis' } });
    await act(async () => fireEvent.click(screen.getByRole('button', { name: /Gir/ })));
    expect(await screen.findByText('Şifre yanlış')).toBeInTheDocument();
    fireEvent.change(pw, { target: { value: 'takim' } });
    await act(async () => fireEvent.click(screen.getByRole('button', { name: /Gir/ })));
    expect(await screen.findByText(/Çalışma alanında proje yok/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Çıkış' })).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
