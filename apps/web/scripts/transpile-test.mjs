import { transformWithOxc } from 'vite'

// TypeScript 7 handles type checking in CI. Use the web build's transformer
// to emit isolated ESM fixtures on every supported Node version.
export async function transpileTest(source) {
  const { code } = await transformWithOxc(source, 'fixture.ts', { target: 'es2022', sourcemap: false })
  return code
}
