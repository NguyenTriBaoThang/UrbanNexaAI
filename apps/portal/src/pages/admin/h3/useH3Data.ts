import { useCallback, useEffect, useState } from 'react'
import { http } from '../../../lib/api'
import { indexRoads, type CatalogPlace, type IndexedRoad, type Reference } from './h3Index'

const base = '/admin/geo-catalog/h3/'

export function useH3Data(res: number) {
  const [generation, setGeneration] = useState(0)
  const [reference, setReference] = useState<Reference>()
  const [catalog, setCatalog] = useState<CatalogPlace[]>()
  const [pointsError, setPointsError] = useState(false)
  const [referenceError, setReferenceError] = useState(false)
  const [roadLayer, setRoadLayer] = useState<{ res: number; roads: IndexedRoad[]; reference: Reference }>()
  const reload = useCallback(() => setGeneration(n => n + 1), [])
  useEffect(() => {
    const abort = new AbortController()
    const config = { signal: abort.signal }
    setPointsError(false)
    setReferenceError(false)
    http.get<CatalogPlace[]>(base + 'points', config).then(r => {
      if (!abort.signal.aborted) setCatalog(r.data)
    }).catch(() => { if (!abort.signal.aborted) setPointsError(true) })
    http.get<Reference>(base + 'reference', config).then(r => {
      if (!abort.signal.aborted) setReference(r.data)
    }).catch(() => { if (!abort.signal.aborted) setReferenceError(true) })
    return () => abort.abort()
  }, [generation])

  useEffect(() => {
    if (!reference) return
    let worker: Worker | undefined
    const fallback = () => setRoadLayer({ res, roads: indexRoads(reference.roads, res), reference })
    try {
      worker = new Worker(new URL('./roads.worker.ts', import.meta.url), { type: 'module' })
      worker.onmessage = ({ data }) => setRoadLayer({ res, roads: data, reference })
      worker.onerror = e => { e.preventDefault(); worker?.terminate(); fallback() }
      worker.postMessage({ roads: reference.roads, res })
    } catch {
      fallback()
    }
    return () => worker?.terminate()
  }, [reference, res])
  const roads = roadLayer?.reference === reference && roadLayer?.res === res ? roadLayer.roads : undefined
  return { catalog, reference, roads, pointsError, referenceError, reload }
}
