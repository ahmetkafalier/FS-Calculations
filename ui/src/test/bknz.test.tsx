import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import App from '../App';
import { fold, searchXref } from '../components/Bknz';
import { snapshotBackend } from '../lib/api';
import { StoreProvider } from '../lib/store';
import type { Snapshot } from '../lib/types';
import snap from './fs07c_snapshot.json';

const SNAP = snap as unknown as Snapshot;
afterEach(() => {
  cleanup();
  window.location.hash = '';
});

function mount(hash = '#/overview') {
  window.location.hash = hash;
  render(
    <StoreProvider backend={snapshotBackend({ fs_engineering: SNAP })}>
      <App />
    </StoreProvider>,
  );
}

describe('Bknz (K-026)', () => {
  it('arama Türkçe harflere duyarsız, kimlik ve başlıkta eşleşeni öne alır', () => {
    expect(fold('Ön İz GENİŞLİĞİ')).toBe('on iz genisligi');
    const hits = searchXref(SNAP.xref!, 'on iz')
    expect(hits[0][0]).toBe('param:vehicle.track_front');
    expect(searchXref(SNAP.xref!, 'lltd', 'req').every(([, n]) => n.kind === 'req')).toBe(true);
    expect(searchXref(SNAP.xref!, '')).toEqual([]);
  });

  it('Ctrl+K ile arar, panelde ilişkileri gösterir, ilişkiler arasında gezinir ve sayfaya gider', async () => {
    mount();
    await screen.findByRole('button', { name: /Ara/ });
    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    const box = await screen.findByRole('textbox', { name: 'Arama' });
    fireEvent.change(box, { target: { value: 'ön iz genişliği' } });
    await screen.findAllByText('Ön iz genişliği');
    fireEvent.keyDown(box, { key: 'Enter' });
    const panel = await screen.findByRole('dialog', { name: 'Bknz' });
    expect(within(panel).getByRole('heading', { name: 'Ön iz genişliği' })).toBeInTheDocument();
    expect(within(panel).getByText(/Kullanan modüller/)).toBeInTheDocument();
    expect(within(panel).getByText(/Kilitleyen gate/)).toBeInTheDocument();
    expect(within(panel).getByText(/mm/)).toBeInTheDocument(); // güncel değer, birimiyle
    // gate'e geç, geri dön
    const gateGroup = within(panel).getByText(/Kilitleyen gate/).closest('section')!;
    fireEvent.click(within(gateGroup).getAllByRole('button')[0]);
    expect(await within(panel).findByText(/Kilitlediği parametreler/)).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole('button', { name: 'Geri' }));
    expect(within(panel).getByRole('heading', { name: 'Ön iz genişliği' })).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole('button', { name: /Sayfasına git/ }));
    expect(window.location.hash).toBe('#/parameters?id=vehicle.track_front');
    expect(screen.queryByRole('dialog', { name: 'Bknz' })).toBeNull();
  });

  it('parametre satırındaki Bknz düğmesi o parametreyi açar', async () => {
    mount('#/parameters?id=vehicle.track_front');
    const row = await screen.findByText('vehicle.track_front');
    fireEvent.click(within(row.closest('tr')!).getByRole('button', { name: /Bknz/ }));
    const panel = await screen.findByRole('dialog', { name: 'Bknz' });
    expect(within(panel).getByText('vehicle.track_front')).toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Bknz' })).toBeNull();
  });
});
