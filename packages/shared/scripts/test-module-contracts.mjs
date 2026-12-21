import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'

const sharedRoot = resolve(import.meta.dirname, '..')
const repoRoot = resolve(sharedRoot, '../..')
const tsPath = resolve(repoRoot, 'apps/web/node_modules/typescript/lib/typescript.js')
const ts = (await import(pathToFileURL(tsPath).href)).default

function transpile(name) {
  return ts.transpileModule(readFileSync(join(sharedRoot, 'src', `${name}.ts`), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
}

const tmpDir = mkdtempSync(join(tmpdir(), 'urbannexa-m1-m5-contracts-'))
try {
  writeFileSync(join(tmpDir, 'package.json'), '{"type":"module"}', 'utf8')
  for (const mod of ['contracts', 'client', 'store', 'mocks']) {
    let code = transpile(mod)
    code = code
      .replace("'./contracts'", "'./contracts.js'")
      .replace("'./store'", "'./store.js'")
      .replace("'./client'", "'./client.js'")
    writeFileSync(join(tmpDir, `${mod}.js`), code, 'utf8')
  }

  const { createApiClient, UrbanNexaApiError } = await import(pathToFileURL(join(tmpDir, 'client.js')).href)
  const { createSharedSelectionStore } = await import(pathToFileURL(join(tmpDir, 'store.js')).href)
  const { createMockFetch } = await import(pathToFileURL(join(tmpDir, 'mocks.js')).href)

  const client = createApiClient({ fetchImpl: createMockFetch() })
  const store = createSharedSelectionStore()

  await test('M1 contract test (Catalog POIs, H3 R9 & Entrances via mock)', async () => {
    const pois = await client.listPois({ district: 'Sài Gòn' }, { traceId: 'm1-contract-trace' })
    assert.ok(Array.isArray(pois) && pois.length >= 1)
    assert.ok(pois[0].h3_r9)
    const entrances = await client.request('GET', `/pois/${encodeURIComponent(pois[0].id)}/entrances`)
    assert.ok(Array.isArray(entrances) && entrances[0].entrance_id.length > 0)
    store.selectPOI(pois[0].id, entrances[0].entrance_id)
    assert.equal(store.getSnapshot().selectedPOIId, pois[0].id)
  })

  await test('M2 contract test (Routing capabilities, matrix meters/seconds & unavailable)', async () => {
    const caps = await client.request('GET', '/routing/capabilities', undefined, { traceId: 'm2-contract-trace' })
    assert.equal(caps.provider, 'mock')
    const matrix = await client.computeRouteMatrix({
      origins: [{ id: 'poi-buu-dien-trung-tam', latitude: 10.7798, longitude: 106.6999 }],
      destinations: [{ id: 'poi-dinh-doc-lap', latitude: 10.777, longitude: 106.6953 }],
      travel_mode: 'walking',
      departure_at: '2026-12-15T09:00:00+07:00',
    })
    assert.equal(matrix.cells[0].distance_m, 620)
    assert.equal(matrix.cells[0].duration_s, 480)
    assert.equal(matrix.cells[2].status, 'unavailable')
  })

  await test('M2-02: typed single-leg and matrix payloads use separate endpoints', async () => {
    const route = {
      origin: { id: 'poi-buu-dien-trung-tam', entrance_id: 'ent-buu-dien-main-gate' },
      destination: { id: 'poi-dinh-doc-lap', latitude: 10.777, longitude: 106.6953 },
      mode: 'walking',
      departure_at: '2026-12-15T09:00:00+07:00',
    }
    const result = await client.computeRoute(route)
    assert.deepEqual(result.origin, route.origin)
    assert.equal(result.status, 'unavailable')
    assert.equal(result.geometry, null)
    assert.equal(result.duration_sec, null)
    const matrix = await client.computeRouteMatrix({
      origins: [route.origin], destinations: [route.destination],
      mode: route.mode, departure_at: route.departure_at,
    })
    assert.equal(matrix.mode, route.mode)
    assert.equal(matrix.cells.length, 1)
    assert.equal(matrix.cells[0].duration_sec, 480)
    assert.equal(matrix.cells[0].distance_m, 620)
    assert.equal(matrix.cells[0].duration_s, undefined)
    const reverse = await client.computeRouteMatrix({
      origins: [route.destination], destinations: [route.origin], mode: 'car', departure_at: route.departure_at,
    })
    assert.equal(reverse.mode, 'car')
    assert.deepEqual(reverse.cells, [{
      origin_id: route.destination.id, destination_id: route.origin.id,
      status: 'unavailable', distance_m: null, duration_sec: null,
    }])
  })

  await test('M3 contract test (AI Concierge session_revision & structured reply)', async () => {
    const reply = await client.request(
      'POST',
      '/chat/message',
      { message: 'Gợi ý Quận 1 buổi sáng' },
      { traceId: 'm3-contract-trace' },
    )
    assert.equal(reply.session_revision, 2)
    assert.equal(reply.assistant_mode, 'mock_offline')
    assert.ok(reply.plan_preview?.itinerary_id)
  })

  await test('M4 contract test (3D GeoViz calibrations & shared selection sync)', async () => {
    const cal = await client.listGeoVizCalibrations({ traceId: 'm4-contract-trace' })
    assert.ok(cal.models.length >= 1)
    assert.ok(cal.models[0].file_url.endsWith('.glb'))
    const pilot = await client.request('GET', '/journey/pilot')
    assert.ok(pilot.ready_experiences >= 4)
  })

  await test('M5 contract test (Plan preview, nullable slot_id, sandbox gate & idempotent booking)', async () => {
    const preview = await client.previewPlan({ itinerary_id: 'itin-mock-001' }, { traceId: 'm5-contract-trace' })
    assert.equal(preview.feasibility_status, 'feasible')
    assert.ok(Number.isInteger(preview.estimated_cost_vnd))
    store.selectPlan(preview.itinerary_id, preview.version)
    store.selectLeg(preview.legs[0].id)
    assert.equal(store.getSnapshot().selectedLegId, 'leg-1-buu-dien-to-dinh')

    const payStatus = await client.request('GET', '/payments/status')
    assert.equal(payStatus.environment, 'sandbox')
    assert.equal(payStatus.payment_live_approved, false)

    const b1 = await client.request('POST', '/bookings', { itinerary_id: preview.itinerary_id }, { idempotencyKey: 'm5-k1' })
    const b2 = await client.request('POST', '/bookings', { itinerary_id: preview.itinerary_id }, { idempotencyKey: 'm5-k1' })
    assert.deepEqual(b1, b2)

    await assert.rejects(
      () => client.getPoi('poi-nonexistent'),
      (err) => err instanceof UrbanNexaApiError && err.status === 404 && err.code === 'HTTP_ERROR',
    )
  })
} finally {
  rmSync(tmpDir, { recursive: true, force: true })
}
