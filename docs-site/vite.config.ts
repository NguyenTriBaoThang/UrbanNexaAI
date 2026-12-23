import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { operations } from './scripts/operations'

// Relative URLs and hash routing keep project Pages independent of the hosting prefix.
export default defineConfig({
  base: './',
  plugins: [
    react(),
    {
      name: 'urban-api-reference',
      resolveId(id) {
        if (id === 'virtual:operations') return '\0' + id
      },
      load(id) {
        if (id === '\0virtual:operations') return 'export default ' + JSON.stringify(operations())
      },
    },
  ],
  build: { chunkSizeWarningLimit: 300 },
})
