import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

const api = 'http://127.0.0.1:8000';
// API yolları geliştirmede yerel sunucuya yönlendirilir; derlenmiş arayüz aynı kökten sunulur (vep serve).
export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  server: { proxy: Object.fromEntries(['/health', '/auth', '/projects', '/view', '/requirements', '/catalog', '/modules', '/tires', '/placeholder-sets'].map((p) => [p, api])) },
  test: { environment: 'jsdom' },
});
