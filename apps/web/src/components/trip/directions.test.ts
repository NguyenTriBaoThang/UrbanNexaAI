import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import {
  buildPlannerHref,
  filterSelectableModes,
  formatDistanceMeters,
  formatDurationSeconds,
  leafletPositionsFromRoute,
} from './directions.ts'

describe('directions UI helpers (M2-16)', () => {
  it('filters modes strictly from backend capabilities without inventing walking', () => {
    assert.deepEqual(filterSelectableModes(['motorcycle', 'car']), ['motorcycle', 'car'])
    assert.deepEqual(filterSelectableModes(['walking']), ['walking'])
    assert.deepEqual(filterSelectableModes([]), [])
  })

  it('formats distance and duration without computing fallback ETA', () => {
    assert.equal(formatDistanceMeters(null), '—')
    assert.equal(formatDistanceMeters(826), '826 m')
    assert.equal(formatDistanceMeters(1450), '1.45 km')
    assert.equal(formatDurationSeconds(null), '—')
    assert.equal(formatDurationSeconds(45), '45 giây')
    assert.equal(formatDurationSeconds(125), '2 phút 5 giây')
  })

  it('converts GeoJSON [lon,lat] to Leaflet [lat,lon] only when status is ok', () => {
    assert.deepEqual(
      leafletPositionsFromRoute({
        status: 'ok',
        geometry: { type: 'LineString', coordinates: [[106.6999, 10.7799], [106.698, 10.7725]] },
      }),
      [[10.7799, 106.6999], [10.7725, 106.698]],
    )
    assert.deepEqual(
      leafletPositionsFromRoute({
        status: 'unreachable',
        geometry: null,
      }),
      [],
    )
    assert.deepEqual(
      leafletPositionsFromRoute({
        status: 'fallback_haversine',
        geometry: null,
      }),
      [],
    )
  })

  it('builds planner link preserving mode and endpoint labels', () => {
    const href = buildPlannerHref({ mode: 'walking', originName: 'Bưu điện', destinationName: 'Dinh Độc Lập' })
    assert.match(href, /^\/planner\?/)
    assert.match(href, /mode=walking/)
  })
})
