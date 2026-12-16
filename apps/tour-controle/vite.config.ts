import { rayfinLocalDev } from '@microsoft/rayfin-local-dev/vite';
import react from '@vitejs/plugin-react-swc';
import { resolve } from 'path';
import { defineConfig, loadEnv } from 'vite';

// The page is the static control tower (public/index.html). The Rayfin bridge is built as a
// classic IIFE script `r4t.config.js` so it runs before the page boot script.
export default defineConfig(({ mode, command }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_');
  const port = env.VITE_PORT ? Number(env.VITE_PORT) : undefined;
  if (command === 'build') {
    const apiUrl = env.VITE_RAYFIN_API_URL;
    const isRemoteBackend = !!apiUrl && !/^https?:\/\/(localhost|127\.0\.0\.1)([:/]|$)/.test(apiUrl);
    if (isRemoteBackend && !env.VITE_RAYFIN_PUBLISHABLE_KEY) {
      throw new Error('Missing VITE_RAYFIN_PUBLISHABLE_KEY: run `rayfin env --framework vite` after `rayfin up`.');
    }
  }
  return {
    plugins: [
      react({
        // Rayfin entities use TC39 Stage-3 decorators.
        useAtYourOwnRisk_mutateSwcOptions({ jsc }) {
          if (!jsc?.parser) return;
          jsc.parser.decorators = true;
          jsc.transform = { ...jsc.transform, decoratorVersion: '2022-03' };
        },
      }),
      rayfinLocalDev(),
    ],
    define: { 'process.env.NODE_ENV': JSON.stringify('production') },
    ...(port ? { server: { port, strictPort: true } } : {}),
    build: {
      target: 'es2022',
      lib: {
        entry: resolve(import.meta.dirname, 'src/bridge.ts'),
        name: 'R4TRayfinBridge',
        formats: ['iife'],
        fileName: () => 'r4t.config.js',
      },
    },
    esbuild: { target: 'es2022' },
  };
});
