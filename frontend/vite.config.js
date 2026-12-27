import { cwd } from 'node:process'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

function validateApiOrigin(value) {
  let url

  try {
    url = new URL(value)
  } catch {
    throw new Error(
      'Set VITE_API_URL to a valid HTTPS backend origin.',
    )
  }

  const host = url.hostname.toLowerCase().replace(/\.+$/, '')

  const local =
    !host ||
    host === 'localhost' ||
    host.endsWith('.localhost') ||
    host === '0.0.0.0' ||
    /^127\.\d+\.\d+\.\d+$/.test(host) ||
    host === '[::]' ||
    host === '[::1]' ||
    host.startsWith('[::ffff:')

  if (
    local ||
    url.protocol !== 'https:' ||
    (value !== url.origin && value !== url.origin + '/')
  ) {
    throw new Error(
      'VITE_API_URL must be a canonical, non-local HTTPS origin.',
    )
  }
}

export default defineConfig(({ command, mode }) => {
  if (command === 'build') {
    const env = loadEnv(mode, cwd(), 'VITE_')

    validateApiOrigin(env.VITE_API_URL)
  }

  return {
    plugins: [react(), tailwindcss()],

    // Frontend tests (Testing Tasks 93-98): `npm test`.
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.js'],
      css: false,
    },
  }
})
