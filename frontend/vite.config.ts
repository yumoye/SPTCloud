import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  server: { proxy: { '/api': process.env.API_PROXY ?? 'http://127.0.0.1:8000' } },
  build: { chunkSizeWarningLimit: 1600 },
  define: { __DEMO__: JSON.stringify(mode === 'demo') },
  test: { environment: 'jsdom', setupFiles: './src/test-setup.ts' },
}));
