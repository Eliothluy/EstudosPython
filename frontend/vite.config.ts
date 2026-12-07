import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const backendPort = process.env.PRA_BACKEND_PORT || '8000';
const frontendPort = Number(process.env.PRA_FRONTEND_PORT || 5173);

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: frontendPort,
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${backendPort}`,
        changeOrigin: true,
      },
    },
  },
  build: {
    target: 'esnext',
    rollupOptions: {
      output: {
        manualChunks: {
          'react-vendor': ['react', 'react-dom', 'react-router-dom'],
          codemirror: [
            '@codemirror/view',
            '@codemirror/state',
            '@codemirror/lang-python',
            '@codemirror/theme-one-dark',
            '@codemirror/commands',
            '@codemirror/language',
            '@codemirror/autocomplete',
          ],
          'markdown-katex': ['react-markdown', 'remark-math', 'rehype-katex', 'katex'],
        },
      },
    },
  },
});
