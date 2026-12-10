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

const tmpDir = mkdtempSync(join(tmpdir(), 'urbannexa-shared-store-'))
try {
  const compile = (name, fixImports = false) => {
    let text = readFileSync(join(sharedRoot, `src/${name}.ts`), 'utf8')
    if (fixImports) {
      text = text.replace(/'\.\/([a-zA-Z0-9_-]+)'/g, "'./$1.js'")
    }
    const js = ts.transpileModule(text, {
      compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
    }).outputText
    writeFileSync(join(tmpDir, `${name}.js`), js, 'utf8')
  }

  writeFileSync(join(tmpDir, 'package.json'), '{"type":"module"}', 'utf8')
  compile('contracts', true)
  compile('client', true)
  compile('store', true)
  compile('mocks', true)

  const { createSharedSelectionStore } = await import(pathToFileURL(join(tmpDir, 'store.js')).href)
  const { createApiClient } = await import(pathToFileURL(join(tmpDir, 'client.js')).href)
  const { createMockFetch, MOCK_PAGE7_POIS, MOCK_PAGE7_PLAN, MOCK_PAGE7_CHAT_REPLY } = await import(
    pathToFileURL(join(tmpDir, 'mocks.js')).href
  )

  await test('SharedSelectionStore maintains POI/entrance/plan/version/leg invariants and notifies listeners', () => {
    const store = createSharedSelectionStore()
    const snapshots = []
    const unsub = store.subscribe(() => snapshots.push(store.getSnapshot()))

    store.selectPOI('poi-buu-dien-trung-tam', 'ent-buu-dien-main-gate')
    assert.equal(store.getSnapshot().selectedPOIId, 'poi-buu-dien-trung-tam')
    assert.equal(store.getSnapshot().selectedEntranceId, 'ent-buu-dien-main-gate')

    // Changing POI clears previous entrance unless specified
    store.selectPOI('poi-dinh-doc-lap')
    assert.equal(store.getSnapshot().selectedEntranceId, null)

    store.selectPlan('itin-mock-001', 1)
    store.selectLeg('leg-1-buu-dien-to-dinh')
    assert.equal(store.getSnapshot().selectedPlanId, 'itin-mock-001')
    assert.equal(store.getSnapshot().planVersion, 1)
    assert.equal(store.getSnapshot().selectedLegId, 'leg-1-buu-dien-to-dinh')

    // Bumping plan version invalidates stale leg selection
    store.setPlanVersion(2)
    assert.equal(store.getSnapshot().planVersion, 2)
    assert.equal(store.getSnapshot().selectedLegId, null)

    store.reset()
    assert.equal(store.getSnapshot().selectedPOIId, null)
    assert.equal(store.getSnapshot().selectedPlanId, null)
    assert.equal(snapshots.length, 6)
    unsub()
  })

  await test('Page 7 Pilot mock fetch lets typed API client run catalog, matrix, plan, and chat standalone', async () => {
    const client = createApiClient({
      baseUrl: 'http://mock.urbannexa.local/api',
      fetchImpl: createMockFetch(),
    })

    const pois = await client.listPois()
    assert.equal(pois.length, MOCK_PAGE7_POIS.length)
    assert.ok(pois.some((p) => p.ward === 'Tân Định'))
    assert.ok(pois.some((p) => p.ward === 'Cầu Ông Lãnh'))

    const entrances = await client.request('GET', '/pois/poi-buu-dien-trung-tam/entrances')
    assert.equal(entrances[0].entrance_id, 'ent-buu-dien-main-gate')

    const matrix = await client.computeRouteMatrix({
      origins: [{ id: 'poi-buu-dien-trung-tam', latitude: 10.7798, longitude: 106.6999 }],
      destinations: [{ id: 'poi-dinh-doc-lap', latitude: 10.777, longitude: 106.6953 }],
      travel_mode: 'walking',
      departure_at: '2026-12-15T09:00:00+07:00',
    })
    assert.equal(matrix.cells[0].distance_m, 620)
    assert.equal(matrix.cells[0].duration_s, 480)
    assert.equal(matrix.cells.at(-1).status, 'unavailable')

    const plan = await client.previewPlan({ itinerary_id: 'itin-mock-001' })
    assert.equal(plan.itinerary_id, MOCK_PAGE7_PLAN.itinerary_id)
    assert.equal(plan.stops[1].slot_id, null)
    assert.equal(plan.legs[0].id, 'leg-1-buu-dien-to-dinh')

    const chat = await client.request('POST', '/chat/message', { message: 'Gợi ý Quận 1' })
    assert.equal(chat.session_revision, MOCK_PAGE7_CHAT_REPLY.session_revision)
    assert.equal(chat.assistant_mode, 'mock_offline')
  })
} finally {
  rmSync(tmpDir, { recursive: true, force: true })
}
