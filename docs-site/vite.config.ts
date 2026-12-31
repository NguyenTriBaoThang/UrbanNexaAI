import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { operations } from './scripts/operations.ts'

// Relative URLs and hash routing keep project Pages independent of the hosting prefix.
export default defineConfig({
  base: './',
  server: {
    // Editors can truncate a stylesheet before writing the new contents.
    // Wait for the save to settle before sending the HMR update.
    watch: { awaitWriteFinish: { stabilityThreshold: 200, pollInterval: 40 } },
  },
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
