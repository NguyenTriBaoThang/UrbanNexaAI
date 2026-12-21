import test from 'node:test'
import assert from 'node:assert/strict'
import { buildIdempotencyKey, buildM4SelectionForPlan, formatDurationMin, formatUtilityPct } from './m5Helpers'

test('M5-18 UI helpers build M4 selection sync payload and format metrics', () => {
  const samplePlan = {
    plan_id: 'plan-abc',
    version: 2,
    stops: [{ poi_id: 'poi-1', entrance_id: 'ent-1' }, { poi_id: 'poi-2', entrance_id: 'ent-2' }],
    legs: [{ leg_id: 'leg-1' }],
  } as any

  const sel = buildM4SelectionForPlan(samplePlan)
  assert.deepEqual(sel, {
    selectedPOIId: 'poi-1',
    selectedEntranceId: 'ent-1',
    selectedPlanId: 'plan-abc',
    planVersion: 2,
    selectedLegId: 'leg-1',
  })

  const sel2 = buildM4SelectionForPlan(samplePlan, samplePlan.stops[1])
  assert.equal(sel2.selectedPOIId, 'poi-2')
  assert.equal(sel2.selectedEntranceId, 'ent-2')

  assert.equal(formatUtilityPct(0.8154), '82%')
  assert.equal(formatUtilityPct(null), '—')
  assert.equal(formatDurationMin(2040), '34 phút')
  assert.equal(formatDurationMin(4500), '1g 15p')
  assert.ok(buildIdempotencyKey('hold', 'plan-abc').startsWith('hold-plan-abc-'))
})
