import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import {
  buildPlannerHref,
  filterSelectableModes,
  formatDistanceMeters,
  formatDurationSeconds,
  leafletPositionsFromRoute,
  leafletPolygons,
  readPlannerLeg,
  routingPoint,
  vietnamDeparture,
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
    assert.equal(formatDurationSeconds(125, 'en'), '2 min 5 s')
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

describe('map and planner handoff', () => {
  it('keeps holes, separate buildings and latitude order for Leaflet', () => {
    const outer = [[106, 10], [107, 10], [107, 11], [106, 10]]
    const hole = [[106.5, 10.1], [106.9, 10.1], [106.9, 10.5], [106.5, 10.1]]
    const shape = leafletPolygons({ type: 'Polygon', coordinates: [outer, hole] })
    assert.deepEqual(shape[0][1][0], [10.1, 106.5])
    assert.deepEqual(leafletPolygons({ type: 'MultiPolygon', coordinates: [[outer, hole], [outer]] }),
      [...shape, [shape[0][0]]])
  })

  it('prefers GPS, then a complete entrance, then the selected point', () => {
    const place = { id: 'poi', latitude: 10, longitude: 106 }
    const entrance = { entrance_id: 'gate', latitude: 10.1, longitude: 106.2 }
    assert.deepEqual(routingPoint(place, entrance, [11, 107]), { id: 'current-gps', latitude: 11, longitude: 107 })
    assert.deepEqual(routingPoint(place, entrance), { id: 'poi', ...entrance })
    assert.deepEqual(routingPoint(place, { ...entrance, longitude: null }), place)
    assert.equal(routingPoint(null), null)
  })

  it('uses stable IDs and converts UTC departures across midnight in Vietnam', () => {
    const href = buildPlannerHref({ mode: 'car', originId: 'p+1', destinationId: 'b&c', departureIso: '2026-12-31T17:30:00Z' })
    const params = new URL(href, 'https://example.test').searchParams
    assert.deepEqual(readPlannerLeg(params), {
      originId: 'p+1', destinationId: 'b&c', transport: 'car', date: '2027-01-01', startTime: '00:30',
    })
    params.delete('origin_id')
    assert.equal(readPlannerLeg(params)?.originId, '')
    params.set('origin_id', 'b&c')
    assert.equal(readPlannerLeg(params), null)
    params.delete('origin_id')
    params.set('mode', 'unrecognized')
    assert.equal(readPlannerLeg(params), null)
    assert.equal(vietnamDeparture('2027-01-01T00:30:00+07:00')?.startTime, '00:30')
    assert.equal(vietnamDeparture('bad-time'), null)
    assert.equal(readPlannerLeg(new URLSearchParams('poi=abc')), null)
  })
})
