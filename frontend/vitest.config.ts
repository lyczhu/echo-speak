import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

// Kept apart from vite.config.ts so the production build never depends on vitest.
export default defineConfig({
  plugins: [vue()],
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.test.ts'],
  },
})
