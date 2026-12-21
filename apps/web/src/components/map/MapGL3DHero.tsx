import { useCallback, useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import goongjs from '@goongmaps/goong-js'
import '@goongmaps/goong-js/dist/goong-js.css'
import { Box, Compass, Moon, RotateCcw, Sun } from 'lucide-react'
import { api, getPOIs } from '../../api/client'
import { loadSiteConfig } from '../../api/siteConfig'
import {
  DEFAULT_CALIBRATIONS,
  sanitizeCalibration,
  type ModelCalibration,
} from '../3d/landmark/types'
import { GOONG_MAPTILES_KEY } from './goongConfig'
import { installMissingStyleImageFallback } from './missingStyleImages'
import type { POI } from '../../types'
import { useTheme } from '../../theme'
import { useTranslation } from '../../i18n'

const MAP_STYLES = {
  night: 'https://tiles.goong.io/assets/goong_map_dark.json',
  day: 'https://tiles.goong.io/assets/goong_map_web.json',
}

// Central District 1 vantage framing Dinh Độc Lập, Nhà thờ Đức Bà, Chợ Bến Thành, Nhà hát TP & Bitexco.
const OVERVIEW_CAMERA = {
  center: [106.6996, 10.7756] as [number, number],
  zoom: 15.25,
  pitch: 62,
  bearing: -22,
}

const SAIGON_LANDMARK_ORDER: Array<{
  id: string
  shortVi: string
  shortEn: string
  bearing: number
}> = [
  { id: 'dinhdoclap', shortVi: 'Dinh Độc Lập', shortEn: 'Independence Palace', bearing: 38 },
  { id: 'bitexco', shortVi: 'Bitexco Tower', shortEn: 'Bitexco Tower', bearing: -28 },
  { id: 'nhathoducba', shortVi: 'Nhà thờ Đức Bà', shortEn: 'Notre-Dame', bearing: 20 },
  { id: 'chobenthanh', shortVi: 'Chợ Bến Thành', shortEn: 'Bến Thành Market', bearing: -16 },
  { id: 'nhahatthanhpho', shortVi: 'Nhà hát TP', shortEn: 'Opera House', bearing: -35 },
  { id: 'landmark81', shortVi: 'Landmark 81', shortEn: 'Landmark 81', bearing: -24 },
]

const BUILDING_LAYER_ID = 'urbannexa-hero-buildings-3d'

interface LoadedLandmarkEntry {
  id: string
  scene: THREE.Scene
  dispose: () => void
}

function addBuildingExtrusions(map: any, isNight: boolean): boolean {
  const style = map.getStyle?.()
  const layers = style?.layers as Array<Record<string, any>> | undefined
  const sources = style?.sources as Record<string, { type?: string }> | undefined
  if (!layers || !sources) return false

  if (layers.some((layer) => layer.id === BUILDING_LAYER_ID || layer.type === 'fill-extrusion')) return true

  const footprint = layers.find(
    (layer) =>
      typeof layer['source-layer'] === 'string' &&
      /building/i.test(layer['source-layer']) &&
      typeof layer.source === 'string' &&
      sources[layer.source]?.type === 'vector'
  )
  if (!footprint?.source || !footprint['source-layer']) return false

  const firstLabel = layers.find((layer) => layer.type === 'symbol')
  map.addLayer(
    {
      id: BUILDING_LAYER_ID,
      type: 'fill-extrusion',
      source: footprint.source,
      'source-layer': footprint['source-layer'],
      ...(footprint.filter ? { filter: footprint.filter } : {}),
      minzoom: 13.2,
      paint: {
        'fill-extrusion-color': isNight
          ? [
              'interpolate',
              ['linear'],
              ['to-number', ['get', 'height'], 10],
              0,
              '#14352d',
              45,
              '#1b5e4d',
              140,
              '#2da98c',
            ]
          : [
              'interpolate',
              ['linear'],
              ['to-number', ['get', 'height'], 10],
              0,
              '#e6dfd0',
              45,
              '#d6cbb6',
              140,
              '#bfb198',
            ],
        'fill-extrusion-height': [
          'interpolate',
          ['linear'],
          ['zoom'],
          13.2,
          0,
          14.6,
          ['max', 8, ['to-number', ['get', 'height'], ['to-number', ['get', 'render_height'], 10]]],
        ],
        'fill-extrusion-base': [
          'max',
          0,
          ['to-number', ['get', 'min_height'], ['to-number', ['get', 'render_min_height'], 0]],
        ],
        'fill-extrusion-opacity': isNight ? 0.82 : 0.72,
        'fill-extrusion-vertical-gradient': true,
      },
    },
    firstLabel?.id
  )
  return true
}

function createPoiMarker(poi: POI, index: number): HTMLElement {
  const marker = document.createElement('div')
  marker.className = 'mapgl3d-poi-marker'
  marker.setAttribute('role', 'img')
  marker.setAttribute('aria-label', poi.name)
  marker.title = poi.name
  const number = document.createElement('span')
  number.textContent = String(index + 1)
  marker.appendChild(number)
  return marker
}

function disposeObject3D(root: THREE.Object3D) {
  root.traverse((node) => {
    if ((node as THREE.Mesh).isMesh) {
      const mesh = node as THREE.Mesh
      mesh.geometry?.dispose()
      const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
      for (const mat of materials) {
        if (!mat) continue
        for (const value of Object.values(mat)) {
          if (value && typeof (value as THREE.Texture).dispose === 'function' && (value as THREE.Texture).isTexture) {
            ;(value as THREE.Texture).dispose()
          }
        }
        mat.dispose()
      }
    }
  })
}

function buildLandmarkScene(raw: THREE.Group): { scene: THREE.Scene; dispose: () => void } {
  raw.traverse((child) => {
    if ((child as THREE.Mesh).isMesh) {
      const mesh = child as THREE.Mesh
      const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
      materials.forEach((m) => {
        if (m) {
          m.side = THREE.DoubleSide
          const stdMat = m as THREE.MeshStandardMaterial
          if (stdMat.roughness !== undefined) {
            stdMat.roughness = Math.min(stdMat.roughness || 0.7, 0.85)
            stdMat.metalness = Math.max(stdMat.metalness || 0.05, 0.1)
          }
        }
      })
    }
  })

  const box = new THREE.Box3().setFromObject(raw)
  const size = box.getSize(new THREE.Vector3())
  const center = box.getCenter(new THREE.Vector3())

  const anchor = new THREE.Group()
  if (size.y > 0) {
    raw.position.set(-center.x, -box.min.y, -center.z)
    const normalizer = new THREE.Group()
    normalizer.scale.setScalar(1 / size.y)
    normalizer.add(raw)
    anchor.add(normalizer)
  } else {
    anchor.add(raw)
  }

  const scene = new THREE.Scene()
  scene.add(new THREE.AmbientLight(0xffffff, 1.35))
  scene.add(new THREE.HemisphereLight(0xfff7ed, 0x334155, 1.25))
  const sun = new THREE.DirectionalLight(0xfff5e6, 2.2)
  sun.position.set(80, 160, 100).normalize()
  scene.add(sun)
  const fill = new THREE.DirectionalLight(0x38bdf8, 0.85)
  fill.position.set(-80, 100, -80).normalize()
  scene.add(fill)
  scene.add(anchor)

  return {
    scene,
    dispose: () => disposeObject3D(anchor),
  }
}

export function MapGL3DHero() {
  const containerRef = useRef<HTMLDivElement>(null)
  const threeCanvasRef = useRef<HTMLCanvasElement>(null)
  const mapRef = useRef<any>(null)
  const markersRef = useRef<any[]>([])
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null)
  const cameraRef = useRef<THREE.Camera | null>(null)
  const loadedModelsRef = useRef<LoadedLandmarkEntry[]>([])
  const calibrationsRef = useRef<Record<string, ModelCalibration>>(DEFAULT_CALIBRATIONS)

  const [pois, setPois] = useState<POI[]>([])
  const [mapKey, setMapKey] = useState<string | null>(null)
  const [calibrations, setCalibrations] = useState<Record<string, ModelCalibration>>(DEFAULT_CALIBRATIONS)
  const [loaded, setLoaded] = useState(false)
  const [mapError, setMapError] = useState(false)
  const [loadedModelIds, setLoadedModelIds] = useState<string[]>([])
  const [activeFocus, setActiveFocus] = useState<string>('overview')

  const { t, locale } = useTranslation()
  const theme = useTheme()
  const [styleMode, setStyleMode] = useState<'night' | 'day'>(() => (theme === 'light' ? 'day' : 'night'))
  const isVi = locale === 'vi'

  calibrationsRef.current = calibrations

  useEffect(() => {
    setStyleMode(theme === 'light' ? 'day' : 'night')
  }, [theme])

  // Load Goong maptiles key & saved 3D landmark calibrations from backend
  useEffect(() => {
    let active = true
    loadSiteConfig().then((cfg) => {
      if (active) setMapKey(cfg.maptiles_key || GOONG_MAPTILES_KEY)
    })
    api
      .get<Record<string, Partial<ModelCalibration>>>('/models-3d/calibration')
      .then(({ data }) => {
        if (!active || !data || typeof data !== 'object') return
        const merged: Record<string, ModelCalibration> = { ...DEFAULT_CALIBRATIONS }
        for (const [key, raw] of Object.entries(data)) {
          if (DEFAULT_CALIBRATIONS[key] && raw) {
            merged[key] = sanitizeCalibration(raw, DEFAULT_CALIBRATIONS[key])
          }
        }
        setCalibrations(merged)
      })
      .catch(() => {
        // Built-in calibrations remain active
      })
    getPOIs('pilot')
      .then((rows) => {
        if (active) {
          setPois(rows.filter((poi) => Number.isFinite(poi.latitude) && Number.isFinite(poi.longitude)).slice(0, 18))
        }
      })
      .catch(() => {
        if (active) setPois([])
      })
    return () => {
      active = false
    }
  }, [])

  // Synchronized frame render of all loaded Saigon WebGL 3D models onto Goong Map
  const renderThreeModels = useCallback(() => {
    const map = mapRef.current
    const renderer = rendererRef.current
    const camera = cameraRef.current
    if (!map || !map.transform || !renderer || !camera) return

    renderer.resetState()
    renderer.clear()

    const entries = loadedModelsRef.current
    if (!entries.length) return

    const baseMatrix = map.transform.customLayerMatrix()
    const cals = calibrationsRef.current

    for (const entry of entries) {
      const cal = cals[entry.id] ?? DEFAULT_CALIBRATIONS[entry.id]
      if (!cal) continue

      const coord = goongjs.MercatorCoordinate.fromLngLat([cal.longitude, cal.latitude], cal.altitude || 0)
      const meterUnits = coord.meterInMercatorCoordinateUnits()
      const modelScale = meterUnits * (cal.scale || 40)

      const rotX90 = new THREE.Matrix4().makeRotationAxis(new THREE.Vector3(1, 0, 0), Math.PI / 2)
      const rotYHeading = new THREE.Matrix4().makeRotationAxis(
        new THREE.Vector3(0, 1, 0),
        ((-cal.heading || 0) * Math.PI) / 180
      )
      const rotXPitch = new THREE.Matrix4().makeRotationAxis(
        new THREE.Vector3(1, 0, 0),
        ((cal.pitch || 0) * Math.PI) / 180
      )
      const rotZRoll = new THREE.Matrix4().makeRotationAxis(
        new THREE.Vector3(0, 0, 1),
        ((cal.roll || 0) * Math.PI) / 180
      )

      const modelMatrix = new THREE.Matrix4()
        .makeTranslation(coord.x, coord.y, coord.z)
        .scale(new THREE.Vector3(modelScale, -modelScale, modelScale))
        .multiply(rotX90)
        .multiply(rotYHeading)
        .multiply(rotXPitch)
        .multiply(rotZRoll)

      camera.projectionMatrix = new THREE.Matrix4().fromArray(baseMatrix).multiply(modelMatrix)
      camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert()

      renderer.resetState()
      renderer.render(entry.scene, camera)
    }
  }, [])

  // Initialize independent WebGL 2 Three.js renderer + sequential GLB loader once
  useEffect(() => {
    const canvas = threeCanvasRef.current
    if (!canvas) return

    let cancelled = false
    const renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: true,
      antialias: true,
      powerPreference: 'high-performance',
    })
    renderer.autoClear = false
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.setSize(canvas.clientWidth || 800, canvas.clientHeight || 520, false)
    renderer.outputColorSpace = THREE.SRGBColorSpace
    renderer.toneMapping = THREE.ACESFilmicToneMapping
    renderer.toneMappingExposure = 1.15

    rendererRef.current = renderer
    cameraRef.current = new THREE.Camera()

    const loader = new GLTFLoader()
    loader.setWithCredentials(true)

    const loadSingleModel = (id: string, url: string) =>
      new Promise<void>((resolve) => {
        loader.load(
          url,
          (gltf) => {
            if (cancelled) {
              disposeObject3D(gltf.scene)
              resolve()
              return
            }
            const built = buildLandmarkScene(gltf.scene)
            loadedModelsRef.current = [...loadedModelsRef.current.filter((m) => m.id !== id), { id, ...built }]
            setLoadedModelIds((prev) => (prev.includes(id) ? prev : [...prev, id]))
            renderThreeModels()
            mapRef.current?.triggerRepaint?.()
            resolve()
          },
          undefined,
          () => {
            // Skip failed model cleanly without blocking remaining landmarks
            resolve()
          }
        )
      })

    // Load all 6 custom Saigon 3D landmarks sequentially so GPU/network stays smooth
    void (async () => {
      for (const spec of SAIGON_LANDMARK_ORDER) {
        if (cancelled) break
        const cal = calibrationsRef.current[spec.id] ?? DEFAULT_CALIBRATIONS[spec.id]
        if (cal?.file_url) {
          // Keep calibrated and newly published assets intact. Use the matching
            // lightweight mesh only for the bundled landmark geometry.
            const file = DEFAULT_CALIBRATIONS[spec.id]?.file_url === cal.file_url
              ? '/cinema/models/' + spec.id + '.glb' : cal.file_url
            await loadSingleModel(spec.id, file)
        }
      }
    })()

    return () => {
      cancelled = true
      for (const entry of loadedModelsRef.current) {
        entry.dispose()
      }
      loadedModelsRef.current = []
      renderer.dispose()
      rendererRef.current = null
      cameraRef.current = null
    }
  }, [renderThreeModels])

  // Re-paint Three.js overlay whenever calibrations finish syncing from API
  useEffect(() => {
    renderThreeModels()
    mapRef.current?.triggerRepaint?.()
  }, [calibrations, renderThreeModels])

  // Initialize Goong GL Map and bind frame synchronization
  useEffect(() => {
    const container = containerRef.current
    if (!container || mapKey === null) return

    let active = true
    setLoaded(false)
    setMapError(false)
    goongjs.accessToken = mapKey

    const map = new goongjs.Map({
      container,
      style: MAP_STYLES[styleMode],
      center: OVERVIEW_CAMERA.center,
      zoom: OVERVIEW_CAMERA.zoom,
      pitch: OVERVIEW_CAMERA.pitch,
      bearing: OVERVIEW_CAMERA.bearing,
      minZoom: 10,
      maxZoom: 19,
      attributionControl: true,
      antialias: true,
    })
    mapRef.current = map
    const removeMissingImageFallback = installMissingStyleImageFallback(map)

    const syncResize = () => {
      const canvas = threeCanvasRef.current
      const renderer = rendererRef.current
      if (canvas && renderer) {
        const rect = container.getBoundingClientRect()
        if (rect.width > 0 && rect.height > 0) {
          renderer.setSize(rect.width, rect.height, false)
        }
      }
      map.resize()
      renderThreeModels()
    }

    const onLoad = () => {
      if (!active) return
      addBuildingExtrusions(map, styleMode === 'night')
      setLoaded(true)
      syncResize()
    }
    const onError = () => {
      if (active && !map.loaded()) setMapError(true)
    }

    map.on('load', onLoad)
    map.on('error', onError)
    map.on('render', renderThreeModels)
    map.on('move', renderThreeModels)
    map.on('zoom', renderThreeModels)
    map.on('pitch', renderThreeModels)
    map.on('rotate', renderThreeModels)

    const resizeObserver = new ResizeObserver(syncResize)
    resizeObserver.observe(container)

    return () => {
      active = false
      resizeObserver.disconnect()
      map.off('load', onLoad)
      map.off('error', onError)
      map.off('render', renderThreeModels)
      map.off('move', renderThreeModels)
      map.off('zoom', renderThreeModels)
      map.off('pitch', renderThreeModels)
      map.off('rotate', renderThreeModels)
      removeMissingImageFallback()
      markersRef.current.forEach((marker) => marker.remove())
      markersRef.current = []
      map.remove()
      if (mapRef.current === map) mapRef.current = null
    }
  }, [styleMode, mapKey, renderThreeModels])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !loaded) return

    markersRef.current.forEach((marker) => marker.remove())
    markersRef.current = pois.map((poi, index) =>
      new goongjs.Marker({
        element: createPoiMarker(poi, index),
        anchor: 'bottom',
      })
        .setLngLat([poi.longitude, poi.latitude])
        .addTo(map)
    )
  }, [loaded, pois])

  const flyToOverview = () => {
    setActiveFocus('overview')
    mapRef.current?.flyTo({
      ...OVERVIEW_CAMERA,
      duration: 1200,
    })
  }

  const flyToLandmark = (id: string, bearing: number) => {
    const cal = calibrations[id] ?? DEFAULT_CALIBRATIONS[id]
    if (!cal || !mapRef.current) return
    setActiveFocus(id)
    const zoom = cal.scale >= 450 ? 15.15 : cal.scale >= 250 ? 15.7 : 17.25
    mapRef.current.flyTo({
      center: [cal.longitude, cal.latitude],
      zoom,
      pitch: 63,
      bearing,
      duration: 1350,
    })
  }

  return (
    <div className="mapgl3d-hero">
      <div
        ref={containerRef}
        className="mapgl3d-canvas"
        role="application"
        aria-label={isVi ? 'Bản đồ WebGL 3D Thành phố Hồ Chí Minh' : 'Ho Chi Minh City WebGL 3D map'}
      />
      <canvas
        ref={threeCanvasRef}
        className="mapgl3d-three-overlay"
        aria-hidden="true"
        style={{
          position: 'absolute',
          inset: 0,
          width: '100%',
          height: '100%',
          pointerEvents: 'none',
          zIndex: 2,
        }}
      />

      {!loaded && !mapError && (
        <div className="mapgl3d-loading" aria-live="polite">
          {isVi ? 'Đang khởi tạo không gian WebGL 3D Sài Gòn…' : 'Initializing Saigon WebGL 3D space…'}
        </div>
      )}
      {mapError && (
        <div className="mapgl3d-error" role="status">
          {isVi
            ? 'Chưa tải được bản đồ. Kiểm tra kết nối và Goong Map Tiles key.'
            : 'Map unavailable. Check your connection and Goong Map Tiles key.'}
        </div>
      )}

      {/* Top Bar: Location + Landmark Quick Fly-To Pills + Day/Night Controls */}
      <div className="mapgl3d-topbar" style={{ zIndex: 4, flexWrap: 'wrap', gap: 8 }}>
        <div className="mapgl3d-landmark-pills" role="group" aria-label={isVi ? 'Bay tới mô hình 3D' : 'Fly to 3D landmark'}>
          <button
            type="button"
            className={`mapgl3d-fly-pill ${activeFocus === 'overview' ? 'active' : ''}`}
            onClick={flyToOverview}
          >
            <Compass size={12} aria-hidden="true" />
            <span>{isVi ? 'Toàn cảnh Quận 1' : 'District 1 3D'}</span>
          </button>
          {SAIGON_LANDMARK_ORDER.map((item) => {
            const ready = loadedModelIds.includes(item.id)
            return (
              <button
                key={item.id}
                type="button"
                className={`mapgl3d-fly-pill ${activeFocus === item.id ? 'active' : ''}`}
                onClick={() => flyToLandmark(item.id, item.bearing)}
                title={isVi ? `Bay tới mô hình 3D ${item.shortVi}` : `Fly to 3D ${item.shortEn}`}
              >
                <Box size={11} aria-hidden="true" style={{ opacity: ready ? 1 : 0.5 }} />
                <span>{isVi ? item.shortVi : item.shortEn}</span>
              </button>
            )
          })}
        </div>

        <div className="mapgl3d-controls">
          <button
            type="button"
            onClick={() => setStyleMode('night')}
            aria-label={t('city3d.modeNight')}
            title={t('city3d.modeNight')}
            className={styleMode === 'night' ? 'active' : ''}
          >
            <Moon size={14} />
          </button>
          <button
            type="button"
            onClick={() => setStyleMode('day')}
            aria-label={t('city3d.modeDay')}
            title={t('city3d.modeDay')}
            className={styleMode === 'day' ? 'active' : ''}
          >
            <Sun size={14} />
          </button>
          <button
            type="button"
            onClick={flyToOverview}
            aria-label={isVi ? 'Đặt lại góc nhìn bản đồ' : 'Reset map view'}
            title={isVi ? 'Đặt lại góc nhìn' : 'Reset view'}
          >
            <RotateCcw size={13} />
          </button>
        </div>
      </div>

      <div className="mapgl3d-bottom-left" style={{ zIndex: 4 }}>
        <span className="mapgl3d-status-dot" />
        <span>
          {loadedModelIds.length < SAIGON_LANDMARK_ORDER.length
            ? isVi
              ? `Đang dựng mô hình 3D: ${loadedModelIds.length}/${SAIGON_LANDMARK_ORDER.length} công trình…`
              : `Loading 3D models: ${loadedModelIds.length}/${SAIGON_LANDMARK_ORDER.length}…`
            : isVi
              ? `${SAIGON_LANDMARK_ORDER.length} mô hình 3D địa danh · ${pois.length} điểm trải nghiệm`
              : `${SAIGON_LANDMARK_ORDER.length} 3D landmarks · ${pois.length} POIs`}
        </span>
      </div>
      <div className="mapgl3d-bottom-right" style={{ zIndex: 4 }}>
        <span>{isVi ? 'WEBGL 3D · MÔ HÌNH ĐỊA DANH SÀI GÒN' : 'WEBGL 3D · SAIGON LANDMARKS'}</span>
      </div>
    </div>
  )
}
