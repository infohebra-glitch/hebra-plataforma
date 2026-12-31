import { defineConfig } from 'astro/config';

// Dominio definitivo (12-11-2026).
export default defineConfig({
  site: 'https://hebraia.com',
  // CSS en línea: la primera pintura no espera a una hoja de estilos aparte.
  build: { format: 'directory', inlineStylesheets: 'always' },
  trailingSlash: 'ignore',
});
