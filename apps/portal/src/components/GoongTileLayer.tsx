import { useEffect, useRef, useState } from 'react'
import { useMap } from 'react-leaflet'
import goongjs from '@goongmaps/goong-js'
import '@goongmaps/goong-js/dist/goong-js.css'

const FALLBACK_GOONG_MAPTILES_KEY =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_GOONG_MAPTILES_KEY ||
  '7LMSzHRsHaOKryYjpUQ29NGQAcrSLFw8ho3tcpXU'

export const GOONG_STYLES = {
  streets: 'https://tiles.goong.io/assets/goong_map_web.json',
  dark: 'https://tiles.goong.io/assets/goong_map_dark.json',
  satellite: 'https://tiles.goong.io/assets/goong_satellite.json',
  highlight: 'https://tiles.goong.io/assets/goong_map_highlight.json',
} as const

export type GoongStyleKey = keyof typeof GOONG_STYLES

let cachedMapKeyPromise: Promise<string> | null = null
function loadGoongMapKey(): Promise<string> {
  if (!cachedMapKeyPromise) {
    cachedMapKeyPromise = fetch('/api/site-config')
      .then((res) => (res.ok ? (res.json() as Promise<{ maptiles_key?: string | null }>) : null))
      .then((data) => data?.maptiles_key || FALLBACK_GOONG_MAPTILES_KEY)
      .catch(() => FALLBACK_GOONG_MAPTILES_KEY)
  }
  return cachedMapKeyPromise
}

/**
 * Synchronized Goong Vector Map (@goongmaps/goong-js) basemap rendered inside a React-Leaflet MapContainer.
 */
export function GoongTileLayer({
  styleUrl,
  styleKey = 'streets',
}: {
  styleUrl?: string
  styleKey?: GoongStyleKey
}) {
  const map = useMap()
  const [mapKey, setMapKey] = useState<string>(FALLBACK_GOONG_MAPTILES_KEY)
  const glMapRef = useRef<any>(null)
  const resolvedStyle = styleUrl || GOONG_STYLES[styleKey] || GOONG_STYLES.streets

  useEffect(() => {
    let active = true
    loadGoongMapKey().then((key) => {
      if (active && key) setMapKey(key)
    })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    const parent = map.getContainer()
    if (!parent || !mapKey) return

    const container = document.createElement('div')
    container.className = 'leaflet-goong-gl-basemap'
    container.style.position = 'absolute'
    container.style.inset = '0'
    container.style.zIndex = '0'
    container.style.pointerEvents = 'none'
    parent.insertBefore(container, parent.firstChild)

    goongjs.accessToken = mapKey
    const initialCenter = map.getCenter()
    const initialZoom = Math.max(0, map.getZoom() - 1)

    let glMap: InstanceType<typeof goongjs.Map>
    try {
      glMap = new goongjs.Map({
        container,
        style: resolvedStyle,
        center: [initialCenter.lng, initialCenter.lat],
        zoom: initialZoom,
        interactive: false,
        attributionControl: false,
        fadeDuration: 0,
      })
    } catch {
      // Browsers without WebGL can still use Leaflet overlays and POI editing.
      container.remove()
      return
    }
    glMapRef.current = glMap

    const attribution = '&copy; <a href="https://goong.io" target="_blank" rel="noreferrer">Goong Maps</a>'
    map.attributionControl?.addAttribution(attribution)

    const syncView = () => {
      const c = map.getCenter()
      const z = Math.max(0, map.getZoom() - 1)
      try {
        glMap.jumpTo({ center: [c.lng, c.lat], zoom: z })
      } catch {
        // Ignore transient init errors
      }
    }

    const handleResize = () => {
      try {
        glMap.resize()
        syncView()
      } catch {
        // Ignore
      }
    }

    map.on('move', syncView)
    map.on('zoom', syncView)
    map.on('moveend', syncView)
    map.on('zoomend', syncView)
    map.on('resize', handleResize)

    glMap.on('load', () => {
      handleResize()
    })

    return () => {
      map.off('move', syncView)
      map.off('zoom', syncView)
      map.off('moveend', syncView)
      map.off('zoomend', syncView)
      map.off('resize', handleResize)
      map.attributionControl?.removeAttribution(attribution)
      glMapRef.current = null
      try {
        glMap.remove()
      } catch {
        // Ignore cleanup error
      }
      container.remove()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, mapKey])

  useEffect(() => {
    const glMap = glMapRef.current
    if (!glMap) return
    try {
      glMap.setStyle(resolvedStyle)
    } catch {
      // Ignore if map not ready
    }
  }, [resolvedStyle])

  return null
}
