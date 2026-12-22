import { useEffect, useRef, useState } from 'react'
import { useMap } from 'react-leaflet'
import { useTranslation } from '../../i18n'
import goongjs from '@goongmaps/goong-js'
import '@goongmaps/goong-js/dist/goong-js.css'
import { loadSiteConfig } from '../../api/siteConfig'
import { GOONG_MAPTILES_KEY } from './goongConfig'

export const GOONG_STYLES = {
  streets: 'https://tiles.goong.io/assets/goong_map_web.json',
  dark: 'https://tiles.goong.io/assets/goong_map_dark.json',
  satellite: 'https://tiles.goong.io/assets/goong_satellite.json',
  highlight: 'https://tiles.goong.io/assets/goong_map_highlight.json',
} as const

export type GoongStyleKey = keyof typeof GOONG_STYLES

interface GoongTileLayerProps {
  styleUrl?: string
  styleKey?: GoongStyleKey
}

/**
 * Synchronized Goong Vector Map (@goongmaps/goong-js) basemap rendered inside a React-Leaflet MapContainer.
 * Keeps all Leaflet markers, polygons, polylines, popups and map events intact while using Goong Maps tiles.
 */
export function GoongTileLayer({ styleUrl, styleKey = 'streets' }: GoongTileLayerProps) {
  const map = useMap()
  const { locale } = useTranslation()
  const [offline, setOffline] = useState(false)
  const [mapKey, setMapKey] = useState<string>(GOONG_MAPTILES_KEY)
  const glMapRef = useRef<any>(null)
  const resolvedStyle = styleUrl || GOONG_STYLES[styleKey] || GOONG_STYLES.streets

  useEffect(() => {
    let active = true
    loadSiteConfig().then((cfg) => {
      if (active && cfg.maptiles_key) {
        setMapKey(cfg.maptiles_key)
      }
    })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    const parent = map.getContainer()
    if (!parent || !mapKey) { setOffline(true); return }
    setOffline(false)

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
      container.remove()
      setOffline(true)
      return
    }
    const timeout = window.setTimeout(() => setOffline(true), 12000)
    glMapRef.current = glMap

    const attribution = '&copy; <a href="https://goong.io" target="_blank" rel="noreferrer">Goong Maps</a>'
    map.attributionControl?.addAttribution(attribution)

    const syncView = () => {
      const c = map.getCenter()
      const z = Math.max(0, map.getZoom() - 1)
      try {
        glMap.jumpTo({ center: [c.lng, c.lat], zoom: z })
      } catch {
        // Ignore transient errors while style is still initializing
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
      if (glMapRef.current !== glMap) return
      window.clearTimeout(timeout)
      setOffline(false)
      handleResize()
    })

    return () => {
      window.clearTimeout(timeout)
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

  return offline ? <span className="nx-no-basemap" role="status">
    {locale === 'vi' ? 'Chưa tải được bản đồ nền' : 'Basemap unavailable'}
  </span> : null
}
