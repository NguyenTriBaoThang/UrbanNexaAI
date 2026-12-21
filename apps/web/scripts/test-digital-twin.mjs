import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'

const webRoot = resolve(import.meta.dirname, '..')
const tsPath = resolve(webRoot, 'node_modules/typescript/lib/typescript.js')
const ts = (await import(pathToFileURL(tsPath).href)).default

function transpileFile(absPath) {
  return ts.transpileModule(readFileSync(absPath, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText
}

const tmpDir = mkdtempSync(join(tmpdir(), 'urbannexa-digital-twin-test-'))
try {
  writeFileSync(join(tmpDir, 'package.json'), '{"type":"module"}', 'utf8')
  writeFileSync(
    join(tmpDir, 'digitalTwinEngine.js'),
    transpileFile(join(webRoot, 'src/lib/digitalTwinEngine.ts')),
    'utf8',
  )
  writeFileSync(
    join(tmpDir, 'sharedStore.js'),
    transpileFile(resolve(webRoot, '../../packages/shared/src/store.ts')),
    'utf8',
  )

  const engine = await import(pathToFileURL(join(tmpDir, 'digitalTwinEngine.js')).href)
  const { createSharedSelectionStore } = await import(
    pathToFileURL(join(tmpDir, 'sharedStore.js')).href
  )

  await test('2D <-> 3D mode adapter preserves POI, entrance, plan, leg, and cursorTime selection', () => {
    const store = createSharedSelectionStore()
    store.selectPOI('poi-dinh-doc-lap', 'ent-palace-ticket-gate')
    store.selectPlan('plan-heritage-walk-01', 1)
    store.selectLeg('leg-1-cathedral-to-palace')
    store.setCursorTime('2026-12-20T12:00:00+07:00')

    store.setMapMode('2d')
    assert.equal(store.getSnapshot().mapMode, '2d')
    assert.equal(store.getSnapshot().selectedPOIId, 'poi-dinh-doc-lap')
    assert.equal(store.getSnapshot().selectedEntranceId, 'ent-palace-ticket-gate')
    assert.equal(store.getSnapshot().selectedPlanId, 'plan-heritage-walk-01')
    assert.equal(store.getSnapshot().selectedLegId, 'leg-1-cathedral-to-palace')
    assert.equal(store.getSnapshot().cursorTime, '2026-12-20T12:00:00+07:00')

    store.setMapMode('3d')
    assert.equal(store.getSnapshot().mapMode, '3d')
    assert.equal(store.getSnapshot().selectedEntranceId, 'ent-palace-ticket-gate')
  })

  await test('Entrance-first routing resolves gate coordinates instead of building centroid', () => {
    const poi = {
      id: 'poi-benthanh',
      name: 'Chợ Bến Thành',
      category: 'market',
      latitude: 10.772527,
      longitude: 106.698018,
      address: 'Lê Lợi',
      entrances: [
        {
          id: 'ent-east',
          poi_id: 'poi-benthanh',
          label: 'Cổng Đông',
          access_type: 'pedestrian',
          latitude: 10.77262,
          longitude: 106.69848,
          is_primary: false,
          active: true,
        },
        {
          id: 'ent-south-main',
          poi_id: 'poi-benthanh',
          label: 'Cổng Nam',
          access_type: 'main',
          latitude: 10.77208,
          longitude: 106.69815,
          is_primary: true,
          active: true,
        },
      ],
    }

    const defaultGate = engine.resolvePoiTargetEntrance(poi)
    assert.equal(defaultGate.entranceId, 'ent-south-main')
    assert.equal(defaultGate.latitude, 10.77208)

    const chosenGate = engine.resolvePoiTargetEntrance(poi, 'ent-east')
    assert.equal(chosenGate.entranceId, 'ent-east')
    assert.equal(chosenGate.longitude, 106.69848)
  })

  await test('Time slider at 12:00 pauses at active stop and interpolates along real leg polyline during transit', () => {
    const plan = {
      itinerary_id: 'plan-1',
      title: 'Test Plan',
      version: 1,
      catalog_version: 'v1',
      network_version: 'v1',
      estimated_cost_vnd: 160000,
      return_deadline: '2026-12-20T17:00:00+07:00',
      stops: [
        {
          id: 'stop-palace',
          poi_id: 'poi-dinh-doc-lap',
          name: 'Dinh Độc Lập',
          stop_type: 'experience_slot',
          entrance_id: 'ent-palace',
          latitude: 10.77785,
          longitude: 106.69632,
          arrival_at: '2026-12-20T10:00:00+07:00',
          start_at: '2026-12-20T10:15:00+07:00',
          departure_at: '2026-12-20T12:15:00+07:00',
          wait_duration_min: 15,
          cost_vnd: 160000,
          has_confirmed_booking: true,
        },
        {
          id: 'stop-market',
          poi_id: 'poi-benthanh',
          name: 'Chợ Bến Thành',
          stop_type: 'poi_visit',
          entrance_id: 'ent-south',
          latitude: 10.77208,
          longitude: 106.69815,
          arrival_at: '2026-12-20T12:35:00+07:00',
          start_at: '2026-12-20T12:35:00+07:00',
          departure_at: '2026-12-20T14:00:00+07:00',
          wait_duration_min: 0,
          cost_vnd: 0,
        },
      ],
      legs: [
        {
          id: 'leg-palace-market',
          from_stop_id: 'stop-palace',
          to_stop_id: 'stop-market',
          mode: 'walking',
          departure_at: '2026-12-20T12:15:00+07:00',
          duration_sec: 1200,
          distance_m: 880,
          status: 'estimated',
          coordinates: [
            [10.77785, 106.69632],
            [10.775, 106.6972],
            [10.77208, 106.69815],
          ],
        },
        {
          id: 'leg-broken',
          from_stop_id: 'stop-market',
          to_stop_id: 'stop-palace',
          mode: 'car',
          departure_at: '2026-12-20T14:00:00+07:00',
          duration_sec: null,
          distance_m: null,
          status: 'unavailable',
          coordinates: [],
        },
      ],
    }

    // 10:05 -> waiting buffer before 10:15 slot
    const waitSnap = engine.evaluateJourneyCursor(plan, '2026-12-20T10:05:00+07:00')
    assert.equal(waitSnap.phase, 'waiting')
    assert.equal(waitSnap.activeStopId, 'stop-palace')

    // 12:00 -> visiting at Dinh Độc Lập gate!
    const noonSnap = engine.evaluateJourneyCursor(plan, '2026-12-20T12:00:00+07:00')
    assert.equal(noonSnap.phase, 'visiting')
    assert.equal(noonSnap.activeStopId, 'stop-palace')
    assert.equal(noonSnap.latitude, 10.77785)

    // 12:25 -> mid-leg transit along polyline with estimated flag
    const transitSnap = engine.evaluateJourneyCursor(plan, '2026-12-20T12:25:00+07:00')
    assert.equal(transitSnap.phase, 'transiting')
    assert.equal(transitSnap.activeLegId, 'leg-palace-market')
    assert.equal(transitSnap.isEstimatedPosition, true)
    assert.ok(transitSnap.latitude < 10.77785 && transitSnap.latitude > 10.77208)

    // Unavailable legs must never render fake straight lines
    assert.equal(engine.shouldRenderLegLine(plan.legs[1]), false)

    // Replan proposal preserves confirmed booking
    const proposed = { ...plan, stops: [plan.stops[0]] }
    const diff = engine.computeReplanProposalDiff(plan, proposed, '2026-12-20T12:00:00+07:00')
    assert.equal(diff.allBookedPreserved, true)
    assert.equal(diff.requiresUserConfirmation, true)
  })

  await test('Viewport/zoom GLB streaming gate, concurrency limit (max=2), version cache busting & XSS guards', async () => {
    assert.equal(engine.sanitizeMapText('<img src=x onerror=alert(1)>'), '&lt;img src=x onerror=alert(1)&gt;')
    assert.equal(engine.isAllowedGlbAssetUri('/models_3d/Ben_Thanh_Market.glb?v=3'), true)
    assert.equal(engine.isAllowedGlbAssetUri('javascript:alert(1)'), false)
    assert.equal(engine.isAllowedGlbAssetUri('https://evil.example/a.glb'), false)

    const asset = {
      glb_id: 'chobenthanh',
      display_name: 'Chợ Bến Thành',
      poi_id: 'poi-1',
      footprint_id: 'fp-1',
      uri: '/models_3d/Ben_Thanh_Market.glb',
      versioned_uri: '/models_3d/Ben_Thanh_Market.glb?v=1',
      anchor_lat: 10.7725,
      anchor_lon: 106.698,
      altitude_m: 0,
      heading_deg: 0,
      pitch_deg: 0,
      roll_deg: 0,
      scale_m: 36,
      lod_min_zoom: 14.8,
      lod_mode: 'glb',
      version: 1,
      file_size_bytes: 1000,
      glb_valid: true,
      license: 'CC-BY-4.0',
      source_name: 'studio',
      review_status: 'approved',
      fallback_to_extrusion: false,
    }

    const inView = { minLat: 10.77, minLon: 106.69, maxLat: 10.78, maxLon: 106.71, zoom: 15.5 }
    const outView = { minLat: 10.80, minLon: 106.75, maxLat: 10.82, maxLon: 106.78, zoom: 15.5 }
    assert.equal(engine.shouldStreamGlbAsset(asset, inView, { mapMode: '3d' }), true)
    assert.equal(engine.shouldStreamGlbAsset(asset, outView, { mapMode: '3d' }), false)
    assert.equal(engine.shouldStreamGlbAsset(asset, { ...inView, zoom: 13.0 }, { mapMode: '3d' }), false)
    assert.equal(engine.shouldStreamGlbAsset(asset, inView, { mapMode: '2d' }), false)
    assert.equal(engine.shouldStreamGlbAsset(asset, inView, { mapMode: '3d', reducedMotion: true }), false)

    const scheduler = new engine.GlbStreamScheduler(2)
    let peakActive = 0
    const loadFake = (id, ver) =>
      scheduler.load(id, ver, async () => {
        peakActive = Math.max(peakActive, scheduler.getActiveCount())
        await new Promise((r) => setTimeout(r, 15))
        return `${id}-v${ver}`
      })

    await Promise.all([loadFake('a', 1), loadFake('b', 1), loadFake('c', 1), loadFake('d', 1)])
    assert.equal(peakActive, 2)
    assert.equal(scheduler.hasCached('a', 1), true)

    // Version bump immediately evicts stale v1 entry!
    await loadFake('a', 2)
    assert.equal(scheduler.hasCached('a', 1), false)
    assert.equal(scheduler.hasCached('a', 2), true)
  })
} finally {
  rmSync(tmpDir, { recursive: true, force: true })
}
