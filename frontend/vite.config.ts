import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const backendProxy = {
  target: 'http://localhost:8000',
  changeOrigin: true,
  rewrite: (path: string) => path.replace(/^\/api/, ''),
};

// Use import.meta.env instead of process.env for better browser compatibility, especially Safari
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': backendProxy,
    },
  },
  preview: {
    proxy: {
      '/api': backendProxy,
    },
  },
  optimizeDeps: { esbuildOptions: { target: 'es2020' } },
  build: {
    target: 'es2020',
    rollupOptions: {
      output: {
        entryFileNames: 'assets/[name].[hash].js',
        chunkFileNames: 'assets/[name].[hash].js',
        assetFileNames: 'assets/[name].[hash][extname]',
      },
    },
  },
});
