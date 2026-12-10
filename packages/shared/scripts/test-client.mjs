import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'

const sharedRoot = resolve(import.meta.dirname, '..')
const repoRoot = resolve(sharedRoot, '../..')

// Transpile client.ts cleanly using workspace TypeScript compiler into a temp folder
const tsPath = resolve(repoRoot, 'apps/web/node_modules/typescript/lib/typescript.js')
const ts = (await import(pathToFileURL(tsPath).href)).default

const tmpDir = mkdtempSync(join(tmpdir(), 'urbannexa-shared-client-'))
try {
  const clientSource = readFileSync(join(sharedRoot, 'src/client.ts'), 'utf8')
  const jsOut = ts.transpileModule(clientSource, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
  const contractsOut = ts.transpileModule(readFileSync(join(sharedRoot, 'src/contracts.ts'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText

  writeFileSync(join(tmpDir, 'package.json'), '{"type":"module"}', 'utf8')
  writeFileSync(join(tmpDir, 'contracts.js'), contractsOut, 'utf8')
  writeFileSync(join(tmpDir, 'client.js'), jsOut.replace("'./contracts'", "'./contracts.js'"), 'utf8')

  const { createApiClient, UrbanNexaApiError } = await import(pathToFileURL(join(tmpDir, 'client.js')).href)

  await test('UrbanNexaApiClient sends X-Request-ID, X-Trace-ID, Bearer token, query params, and Idempotency-Key', async () => {
    const calls = []
    const client = createApiClient({
      baseUrl: 'http://localhost:8000/api',
      getAccessToken: () => 'jwt-sample-token',
      fetchImpl: async (url, init) => {
        calls.push({ url: String(url), init })
        return new Response(JSON.stringify([{ id: 'poi-1' }]), {
          status: 200,
          headers: {
            'Content-Type': 'application/json',
            'X-Request-ID': 'trace-resp-1',
            'X-Trace-ID': '4bf92f3577b34da6a3ce929d0e0e4736',
          },
        })
      },
    })

    const res = await client.listPois(
      { limit: 15, offset: 30, district: 'Bến Thành' },
      { requestId: 'trace-req-1', traceId: '4bf92f3577b34da6a3ce929d0e0e4736', idempotencyKey: 'idem-abc' },
    )
    assert.deepEqual(res, [{ id: 'poi-1' }])
    assert.equal(calls.length, 1)
    assert.match(calls[0].url, /\/api\/pois\?limit=15&offset=30&district=B/)
    assert.equal(calls[0].init.headers['X-Request-ID'], 'trace-req-1')
    assert.equal(calls[0].init.headers['X-Trace-ID'], '4bf92f3577b34da6a3ce929d0e0e4736')
    assert.equal(calls[0].init.headers['Idempotency-Key'], 'idem-abc')
    assert.equal(calls[0].init.headers.Authorization, 'Bearer jwt-sample-token')
  })

  await test('UrbanNexaApiClient parses ApiErrorEnvelope into UrbanNexaApiError', async () => {
    const client = createApiClient({
      baseUrl: 'http://localhost:8000/api',
      fetchImpl: async () =>
        new Response(
          JSON.stringify({
            error: {
              code: 'VALIDATION_ERROR',
              message: 'Request validation failed.',
              details: [{ field: 'body.start_at', message: 'Field required' }],
              request_id: 'err-req-9',
            },
          }),
          { status: 422, headers: { 'Content-Type': 'application/json', 'X-Request-ID': 'err-req-9', 'X-Trace-ID': 'trace-err-9' } },
        ),
    })

    await assert.rejects(
      () => client.previewPlan({}, { traceId: 'trace-err-9' }),
      (err) =>
        err instanceof UrbanNexaApiError &&
        err.status === 422 &&
        err.code === 'VALIDATION_ERROR' &&
        err.requestId === 'err-req-9' &&
        err.traceId === 'trace-err-9' &&
        err.details.length === 1,
    )
  })
} finally {
  rmSync(tmpDir, { recursive: true, force: true })
}
