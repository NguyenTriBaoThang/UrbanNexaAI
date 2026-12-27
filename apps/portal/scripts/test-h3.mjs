import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { gridDisk, latLngToCell } from 'h3-js'
import { groupCells, indexPoints, indexRoads, normalize, osmUrl } from '../src/pages/admin/h3/h3Index.ts'

const reference = JSON.parse(readFileSync(new URL('../../api/data/h3_q1.json', import.meta.url), 'utf8'))

test('reference points belong to one standard cell at every supported resolution', () => {
  for (const res of [7, 8, 9, 10, 11]) {
    const points = indexPoints([], reference.places, 'reference', res)
    const cells = groupCells(points, [], null)
    assert.equal(cells.reduce((sum, c) => sum + c.points, 0), 5037)
    if (res === 9) {
      assert.equal(cells.length, 132)
      assert.deepEqual(cells[0], { id: '8965b566063ffff', points: 263, roads: 0 })
    }
  }
})

test('combined view uses the catalog point for a known source, retaining the original in reference mode', () => {
  const p = reference.places[0]
  const catalog = [{ ...p, id: 'catalog', source_url: osmUrl(p.id) }]
  assert.equal(indexPoints(catalog, [p], 'both', 9).length, 1)
  assert.equal(indexPoints(catalog, [p], 'both', 9)[0].id, 'catalog')
  assert.equal(indexPoints(catalog, [p], 'reference', 9)[0].id, p.id)
  assert.equal(normalize(' Địa Điểm '), 'dia diem')
})

test('a road crossing an intermediate cell is counted once even on a return segment', () => {
  const a = [106.69, 10.777], b = [106.71, 10.777]
  const [line] = indexRoads([{ id: 'test', coordinates: [a, b, a] }], 9)
  const mid = latLngToCell(10.777, 106.7, 9)
  assert.ok(line.cells.includes(mid))
  assert.equal(new Set(line.cells).size, line.cells.length)
  assert.deepEqual(groupCells([], [line], new Set([mid])), [{ id: mid, points: 0, roads: 1 }])
  assert.equal(groupCells([], [line], new Set(gridDisk(mid, 1))).length, 7)
})

test('all District 1 road vertices are covered, including at the most detailed resolution', () => {
  const roads = indexRoads(reference.roads, 11)
  assert.equal(roads.length, 5115)
  for (const road of roads) {
    for (const [lon, lat] of road.coordinates) assert.ok(road.cells.includes(latLngToCell(lat, lon, 11)))
  }
})
