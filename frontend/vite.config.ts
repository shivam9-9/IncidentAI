import path from 'path';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5173,
    proxy: {
      // Agent service (investigations, reasoning, replay) — must come before /api
      '/api/v2': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      // Spring Boot backend (incidents, logs, metrics, etc.)
      '/api': {
        target: 'http://localhost:8081',
        changeOrigin: true,
      },
    },
  },
});
