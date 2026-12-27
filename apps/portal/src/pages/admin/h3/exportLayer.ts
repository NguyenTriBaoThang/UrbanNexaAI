import { cellToBoundary } from 'h3-js'
import type { Bucket, IndexedRoad, Point } from './h3Index'

export function exportLayer(layer: 'points' | 'roads' | 'cells', res: number, points: Point[], roads: IndexedRoad[], cells: Bucket[]) {
  const features = layer === 'cells' ? cells.map(c => ({
    type: 'Feature', properties: c, geometry: { type: 'Polygon', coordinates: [cellToBoundary(c.id, true)] },
  })) : layer === 'roads' ? roads.map(({ coordinates, ...properties }) => ({
    type: 'Feature', properties, geometry: { type: 'LineString', coordinates },
  })) : points.map(p => ({
    type: 'Feature', properties: { id: p.id, name: p.name, category: p.category, origin: p.origin, cell: p.cell },
    geometry: { type: 'Point', coordinates: [p.lon, p.lat] },
  }))
  const data = { type: 'FeatureCollection', resolution: res, features,
    attribution: 'UrbanNexaAI · District 1 reference © OpenStreetMap contributors, ODbL 1.0 · https://www.openstreetmap.org/copyright' }
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: 'application/geo+json' }))
  link.download = 'urban-h3-r' + res + '-' + layer + '.geojson'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
