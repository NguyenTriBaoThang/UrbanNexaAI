import { cellToBoundary, getHexagonEdgeLengthAvg, gridDisk, latLngToCell, UNITS } from 'h3-js'

export type XY = [number, number] // GeoJSON longitude, latitude
export interface Place {
  id: string
  name: string
  lat: number
  lon: number
  category: string
  subtype?: string
  address: string | null
  hours: string | null
}
export interface CatalogPlace extends Place {
  status: string
  verification: string
  internal_cell: string | null
  revision: number
  source_url: string | null
}
export interface Road {
  id: string
  name: string
  kind: string
  oneway: string | null
  coordinates: XY[]
}
export type Point = (Place & { origin: 'reference' } | CatalogPlace & { origin: 'catalog' }) & { cell: string }
export interface Reference {
  places: Place[]
  roads: Road[]
  attribution: string
  poi_timestamp: string
  road_timestamp: string
}
export type IndexedRoad = Road & { cells: string[] }
export interface Bucket { id: string; points: number; roads: number }
export type Source = 'catalog' | 'reference' | 'both'

export function normalize(text: string) {
  return text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/đ/g, 'd').trim()
}

export function osmUrl(id: string) {
  return 'https://www.openstreetmap.org/' + id
}

export function indexPoints(catalog: CatalogPlace[], reference: Place[], source: Source, res: number) {
  const points: Point[] = []
  const known = new Set(catalog.map(p => p.source_url))
  if (source !== 'reference') {
    for (const p of catalog) {
      points.push({ ...p, origin: 'catalog', cell: latLngToCell(p.lat, p.lon, res) })
    }
  }
  if (source !== 'catalog') {
    for (const p of reference) {
      if (source === 'both' && known.has(osmUrl(p.id))) continue
      points.push({ ...p, origin: 'reference', cell: latLngToCell(p.lat, p.lon, res) })
    }
  }
  return points
}

export function groupCells(points: Point[], roads: IndexedRoad[], region: Set<string> | null) {
  const buckets = new Map<string, Bucket>()
  const ensure = (id: string) => {
    if (!buckets.has(id)) buckets.set(id, { id, points: 0, roads: 0 })
    return buckets.get(id)!
  }
  if (region) for (const id of region) ensure(id)
  for (const point of points) {
    if (!region || region.has(point.cell)) ensure(point.cell).points++
  }
  for (const road of roads) {
    for (const id of road.cells) if (!region || region.has(id)) ensure(id).roads++
  }
  return [...buckets.values()].sort((a, b) => b.points - a.points || b.roads - a.roads || a.id.localeCompare(b.id))
}

// Local intersection in lon/lat, matching the straight segments of District 1 GeoJSON.
function intersects(a: XY, b: XY, c: XY, d: XY) {
  const cross = (p: XY, q: XY, r: XY) => (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
  return [0, 1].every(i => Math.max(a[i], b[i]) >= Math.min(c[i], d[i]) && Math.max(c[i], d[i]) >= Math.min(a[i], b[i]))
    && cross(a, b, c) * cross(a, b, d) <= 0 && cross(c, d, a) * cross(c, d, b) <= 0
}

export function indexRoads(roads: Road[], res: number): IndexedRoad[] {
  const edge = getHexagonEdgeLengthAvg(res, UNITS.m)
  const rings = new Map<string, XY[]>()
  const neighbors = new Map<string, string[]>()
  return roads.map(road => {
    const cells = new Set<string>()
    const vertices = road.coordinates.map(([x, y]) => latLngToCell(y, x, res))
    for (const id of vertices) cells.add(id)
    for (let i = 1; i < vertices.length; i++) {
      if (vertices[i] === vertices[i - 1]) continue
      const a = road.coordinates[i - 1], b = road.coordinates[i]
      const dx = b[0] - a[0], dy = b[1] - a[1]
      // Sample only to find candidates. Test segment vs polygon edges to include slivers
      // and avoid counting nearby roads which do not actually intersect the cell.
      const steps = Math.ceil(Math.hypot(dx, dy) * 111400 / edge)
      const candidates = new Set<string>()
      for (let j = 0; j <= steps; j++) {
        const cell = latLngToCell(a[1] + dy * j / steps, a[0] + dx * j / steps, res)
        if (!neighbors.has(cell)) neighbors.set(cell, gridDisk(cell, 1))
        for (const n of neighbors.get(cell)!) candidates.add(n)
      }
      for (const id of candidates) {
        if (cells.has(id)) continue
        if (!rings.has(id)) rings.set(id, cellToBoundary(id, true))
        const ring = rings.get(id)!
        if (ring.some((p, j) => j > 0 && intersects(a, b, ring[j - 1], p))) cells.add(id)
      }
    }
    return { ...road, cells: [...cells] }
  })
}
