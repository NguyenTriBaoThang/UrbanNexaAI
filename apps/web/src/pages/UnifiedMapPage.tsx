import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Box, FileSpreadsheet, Globe2, Map as MapIcon, Navigation, PlusCircle, Sparkles } from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../auth'
import { landmarkHue } from '../categories'
import { useTranslation } from '../i18n'
import { useTripField } from '../journey'
import { useSharedSelection } from '../lib/sharedState'
import { useTheme } from '../theme'
import type { TwinAsset } from '../lib/digitalTwinEngine'
import { DEFAULT_CALIBRATIONS, type ModelCalibration } from '../components/3d/landmark/types'
import { getInteriorSceneByLandmarkId } from '../components/3d/interiorRegistry'
import { Map3DLandmarkViewer } from '../components/3d/Map3DLandmarkViewer'
import { Map3DGuidePanel } from '../components/3d/Map3DGuidePanel'
import { Walkthrough3D } from '../components/3d/Walkthrough3D'
import { UnifiedExplore2D } from '../components/map/UnifiedExplore2D'
import { UnifiedDirectionsView } from '../components/map/UnifiedDirectionsView'
import { ContributePOIModal } from '../components/map/ContributePOIModal'
import type { GoongStyleKey } from '../components/map/GoongTileLayer'
import './unifiedMap.css'

const Vietnam34MapPage = lazy(() =>
  import('./Vietnam34MapPage').then((m) => ({ default: m.Vietnam34MapPage })),
)

export type UnifiedMapTab = 'explore' | '3d' | 'directions' | 'vietnam'

interface UnifiedMapPageProps {
  defaultTab?: UnifiedMapTab
}

const VALID_TABS: UnifiedMapTab[] = ['explore', '3d', 'directions', 'vietnam']
const HIDDEN_LANDMARK_IDS = new Set(['gyeongbokgung'])

export function UnifiedMapPage({ defaultTab = 'explore' }: UnifiedMapPageProps) {
  const { user, loading: authLoading } = useAuth()
  const { t, locale } = useTranslation()
  const theme = useTheme()
  const vi = locale === 'vi'
  const [searchParams, setSearchParams] = useSearchParams()
  const { selectPOI } = useSharedSelection()

  const requestedTab = searchParams.get('tab') as UnifiedMapTab | null
  const requestedLandmark = searchParams.get('landmark')
  const requestedOrigin = searchParams.get('origin') || ''
  const requestedDest = searchParams.get('dest') || ''
  const previewJobId = searchParams.get('meshyPreview') || undefined

  const activeTab: UnifiedMapTab =
    requestedTab && VALID_TABS.includes(requestedTab)
      ? requestedTab
      : requestedLandmark
        ? '3d'
        : requestedDest || requestedOrigin
          ? 'directions'
          : defaultTab

  const [basemapStyle, setBasemapStyle] = useState<GoongStyleKey>(() => (theme === 'dark' ? 'dark' : 'streets'))
  const [contribOpen, setContribOpen] = useState(false)
  const [contribCenter, setContribCenter] = useState<[number, number]>([10.7765, 106.6995])

  // Admin Meshy calibration preview (kept 100% compatible with /map-3d?meshyPreview=...)
  const [draft, setDraft] = useState<ModelCalibration | null>(null)
  const [draftError, setDraftError] = useState('')

  useEffect(() => {
    setDraft(null)
    setDraftError('')
    if (!previewJobId || authLoading || !user) return
    let active = true
    api
      .get<ModelCalibration>(`/admin/meshy/jobs/${previewJobId}/calibration`)
      .then((r) => {
        if (active) setDraft(r.data)
      })
      .catch(() => {
        if (active) setDraftError(t('map3d.draftError'))
      })
    return () => {
      active = false
    }
  }, [previewJobId, authLoading, user, t])

  // 3D Landmarks state
  const [selectedLandmark, setSelectedLandmark] = useTripField('modelId')
  const [registry, setRegistry] = useState<Record<string, ModelCalibration> | null>(null)
  const landmarks = registry ?? DEFAULT_CALIBRATIONS
  const [approvedAssets, setApprovedAssets] = useState<TwinAsset[]>([])
  const [walkOpen, setWalkOpen] = useState(false)

  useEffect(() => {
    if (activeTab !== '3d' || previewJobId || registry) return
    let active = true
    Promise.allSettled([
      api.get<Record<string, ModelCalibration>>('/models-3d/calibration'),
      api.get<TwinAsset[]>('/digital-twin/assets'),
    ]).then(([calRes, assetRes]) => {
      if (!active) return
      const next = { ...DEFAULT_CALIBRATIONS }
      if (calRes.status === 'fulfilled' && calRes.value.data && typeof calRes.value.data === 'object') {
        Object.assign(next, calRes.value.data)
      }
      if (assetRes.status === 'fulfilled' && Array.isArray(assetRes.value.data)) {
        setApprovedAssets(assetRes.value.data)
        for (const asset of assetRes.value.data) {
          if (asset.review_status === 'approved' && asset.glb_valid) {
            next[asset.glb_id] = {
              ...(next[asset.glb_id] ?? {}),
              model_name: asset.glb_id,
              display_name: asset.display_name,
              file_url: asset.versioned_uri || asset.uri,
              latitude: asset.anchor_lat,
              longitude: asset.anchor_lon,
              altitude: asset.altitude_m,
              heading: asset.heading_deg,
              pitch: asset.pitch_deg,
              roll: asset.roll_deg,
              scale: asset.scale_m,
              poi_id: asset.poi_id ?? undefined,
            }
          }
        }
      }
      setRegistry(next)
    })
    return () => { active = false }
  }, [activeTab, previewJobId, registry])

  const landmarkIds = useMemo(
    () =>
      [
        ...Object.keys(DEFAULT_CALIBRATIONS),
        ...Object.keys(landmarks).filter((id) => !(id in DEFAULT_CALIBRATIONS)),
      ].filter((id) => !HIDDEN_LANDMARK_IDS.has(id)),
    [landmarks],
  )

  const linkedLandmarks = useMemo(
    () => approvedAssets.filter((a) => a.poi_id !== null && a.review_status === 'approved'),
    [approvedAssets],
  )

  // Resolve a deep link before mounting the viewer, so it never downloads an unrelated GLB.
  const safeSelectedLandmark = requestedLandmark && landmarkIds.includes(requestedLandmark)
    ? requestedLandmark
    : landmarkIds.includes(selectedLandmark) ? selectedLandmark : 'nhathoducba'
  useEffect(() => {
    if (registry && activeTab === '3d' && safeSelectedLandmark !== selectedLandmark) {
      setWalkOpen(false)
      setSelectedLandmark(safeSelectedLandmark)
    }
  }, [registry, activeTab, safeSelectedLandmark, selectedLandmark, setSelectedLandmark])
  const selectedAsset = linkedLandmarks.find((a) => a.glb_id === safeSelectedLandmark)
  const selectedCalibration = landmarks[safeSelectedLandmark] ?? DEFAULT_CALIBRATIONS.nhathoducba
  const activeInteriorScene = getInteriorSceneByLandmarkId(safeSelectedLandmark)
  const canWalkthrough = Boolean(activeInteriorScene)
  const selectedPoiId = selectedAsset?.poi_id ?? selectedCalibration.poi_id ?? activeInteriorScene?.poiIdHint ?? null

  const switchTab = (tab: UnifiedMapTab, extra?: Record<string, string | null>) => {
    setWalkOpen(false)
    const next = new URLSearchParams(searchParams)
    next.set('tab', tab)
    if (extra) {
      for (const [k, v] of Object.entries(extra)) {
        if (v === null) next.delete(k)
        else next.set(k, v)
      }
    }
    setSearchParams(next, { replace: true })
  }

  const handleChooseLandmark = (glbId: string) => {
    setWalkOpen(false)
    setSelectedLandmark(glbId)
    const matchedAsset = approvedAssets.find((a) => a.glb_id === glbId)
    const poiId = matchedAsset?.poi_id ?? landmarks[glbId]?.poi_id ?? null
    if (poiId) selectPOI(poiId)
  }

  const handleNavigateDirections = (poiId: string) => {
    switchTab('directions', { dest: poiId, origin: null, landmark: null })
  }

  const handleOpenLandmark3D = (landmarkId: string, poiId?: string) => {
    handleChooseLandmark(landmarkId)
    if (poiId) selectPOI(poiId)
    switchTab('3d', { landmark: landmarkId, dest: null })
  }

  // Keep Meshy admin draft calibration preview intact
  if (previewJobId) {
    return (
      <div className="p-3">
        <p className="form-alert-3d">{t('map3d.draftNotice')}</p>
        {authLoading ? (
          <p>{t('map3d.authChecking')}</p>
        ) : (
          !user && (
            <section className="my-4 rounded-xl bg-white p-6">
              <h1 className="text-xl font-bold">{t('map3d.loginTitle')}</h1>
              <p className="my-3">{t('map3d.loginDesc')}</p>
              <Link
                className="btn-primary-3d"
                to="/login"
                state={{ from: `/map-3d?${searchParams.toString()}` }}
              >
                {t('map3d.loginButton')}
              </Link>
            </section>
          )
        )}
        {draftError && <p role="alert">{draftError}</p>}
        {!authLoading && user && !draft && !draftError && <p>{t('map3d.loadingDraft')}</p>}
        {draft && (
          <Map3DLandmarkViewer
            key={previewJobId}
            modelId={draft.model_name}
            previewJobId={previewJobId}
            defaultCalibration={draft}
            className="h-[80vh]"
          />
        )}
      </div>
    )
  }

  const tabs: Array<{ id: UnifiedMapTab; label: string; desc: string; Icon: typeof MapIcon }> = [
    {
      id: 'explore',
      label: vi ? 'Khám phá 2D' : '2D Explore',
      desc: vi ? 'Bản đồ Goong, POI, Khối nhà & H3' : 'Goong map, POIs, footprints & H3',
      Icon: MapIcon,
    },
    {
      id: '3d',
      label: vi ? 'Công trình 3D' : '3D Landmarks',
      desc: vi ? 'Mô hình 3D & Vào bên trong' : '3D models & Interior walk',
      Icon: Box,
    },
    {
      id: 'directions',
      label: vi ? 'Chỉ đường' : 'Directions',
      desc: vi ? 'Tìm đường theo cổng vào' : 'Entrance-aware routing',
      Icon: Navigation,
    },
    {
      id: 'vietnam',
      label: vi ? '34 Tỉnh Việt Nam' : '34 Provinces',
      desc: vi ? 'Ranh giới 2025 & 170 ảnh' : '2025 boundaries & gallery',
      Icon: Globe2,
    },
  ]

  return (
    <div className={`umap-page ${activeTab === 'vietnam' ? 'is-scrollable' : 'is-viewport'}`}>
      {/* Unified Map Top Command Bar */}
      <header className="umap-command-bar">
        <div className="umap-title-group">
          <span className="umap-kicker">GeoAI · Goong Maps</span>
          <h1>{vi ? 'Bản đồ đô thị hợp nhất' : 'Unified City Map'}</h1>
        </div>

        <nav className="umap-tab-switcher" role="tablist" aria-label={vi ? 'Chế độ bản đồ' : 'Map modes'}>
          {tabs.map(({ id, label, Icon }) => {
            const active = activeTab === id
            return (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={active}
                className={`umap-tab-btn ${active ? 'is-active' : ''}`}
                onClick={() => switchTab(id)}
              >
                <Icon size={16} aria-hidden="true" />
                <span>{label}</span>
              </button>
            )
          })}
        </nav>

        <div className="umap-quick-cta">
          <button
            type="button"
            className="btn-line btn-sm"
            onClick={() => setContribOpen(true)}
          >
            <PlusCircle size={14} aria-hidden="true" />
            <span>{vi ? 'Đóng góp POI' : 'Contribute POI'}</span>
          </button>
          {user?.role === 'admin' && (
            <Link to="/admin/contributions" className="btn-line btn-sm">
              <FileSpreadsheet size={14} aria-hidden="true" />
              <span>{vi ? 'Duyệt Sheet POI' : 'Verify Sheet'}</span>
            </Link>
          )}
          <Link to="/chat" className="btn-line btn-sm">
            <Sparkles size={14} aria-hidden="true" />
            <span>{vi ? 'Lập lịch trình AI' : 'AI Trip Plan'}</span>
          </Link>
        </div>
      </header>

      {/* Active Map Workspace */}
      <div className="umap-stage">
        {activeTab === 'explore' && (
          <UnifiedExplore2D
            basemapStyle={basemapStyle}
            onBasemapStyleChange={setBasemapStyle}
            onNavigateDirections={handleNavigateDirections}
            onOpenLandmark3D={handleOpenLandmark3D}
            onContributeAtPoint={(lat, lon) => {
              setContribCenter([lat, lon])
              setContribOpen(true)
            }}
          />
        )}

        {activeTab === '3d' && !registry && (
          <p role="status" className="p-5">{vi ? 'Đang tải danh sách địa danh…' : 'Loading landmarks…'}</p>
        )}
        {activeTab === '3d' && registry && (
          <div className="umap-3d-wrap">
            {/* Compact Floating Landmark Selector Strip */}
            <div className="umap-3d-bar" role="group" aria-label={t('map3d.landmarks')}>
              <div className="umap-3d-chips">
                {landmarkIds.map((id) => {
                  const landmark = landmarks[id] ?? DEFAULT_CALIBRATIONS[id]
                  if (!landmark) return null
                  const hasInside = Boolean(getInteriorSceneByLandmarkId(id))
                  return (
                    <button
                      key={id}
                      type="button"
                      className="plate umap-3d-chip"
                      data-hue={landmarkHue[id]}
                      aria-pressed={safeSelectedLandmark === id}
                      onClick={() => handleOpenLandmark3D(id)}
                    >
                      {hasInside && <Sparkles size={12} aria-hidden="true" />}
                      <span>{landmark.display_name}</span>
                    </button>
                  )
                })}
              </div>

              <div className="umap-3d-actions">
                {selectedPoiId && (
                  <>
                    <button
                      type="button"
                      className="btn-line btn-sm"
                      onClick={() => handleNavigateDirections(selectedPoiId)}
                    >
                      <Navigation size={14} aria-hidden="true" />
                      <span>{vi ? 'Chỉ đường tới đây' : 'Directions'}</span>
                    </button>
                    <button
                      type="button"
                      className="btn-line btn-sm"
                      onClick={() => {
                        selectPOI(selectedPoiId)
                        switchTab('explore')
                      }}
                    >
                      <MapIcon size={14} aria-hidden="true" />
                      <span>{vi ? 'Xem trên 2D' : 'View on 2D'}</span>
                    </button>
                    <Link className="btn-line btn-sm" to={`/places/${encodeURIComponent(selectedPoiId)}`}>
                      {t('map3d.placePage')}
                    </Link>
                  </>
                )}
              </div>
            </div>

            {safeSelectedLandmark.startsWith('meshy-') && (
              <p className="twin-note m-2">{t('map3d.modelCalibrating')}</p>
            )}

            <div className="umap-3d-viewport">
              {canWalkthrough && !walkOpen && (
                <button
                  type="button"
                  onClick={() => setWalkOpen(true)}
                  className="btn-mark map-enter umap-enter-3d-btn"
                >
                  <Box size={16} aria-hidden="true" />
                  <span>
                    {activeInteriorScene
                      ? safeSelectedLandmark === 'nhathoducba'
                        ? t('map3d.walkthroughCathedral')
                        : `${vi ? 'Vào bên trong 3D' : 'Enter 3D Inside'} · ${selectedCalibration.display_name}`
                      : t('map3d.walkthroughPalace')}
                  </span>
                </button>
              )}

              <Map3DLandmarkViewer
                modelId={safeSelectedLandmark}
                defaultCalibration={selectedCalibration}
                onEnterInside={canWalkthrough ? () => setWalkOpen(true) : undefined}
                className="h-full min-h-[620px] w-full"
              />
              <Map3DGuidePanel landmark={selectedCalibration} modelId={safeSelectedLandmark} />

              {walkOpen && (
                <Walkthrough3D
                  url={activeInteriorScene ? activeInteriorScene.modelUrl : selectedCalibration.file_url}
                  title={activeInteriorScene ? activeInteriorScene.titleVi : selectedCalibration.display_name}
                  mode={activeInteriorScene ? 'interior' : 'exterior'}
                  sceneConfig={activeInteriorScene}
                  onClose={() => setWalkOpen(false)}
                />
              )}
            </div>
          </div>
        )}

        {activeTab === 'directions' && (
          <UnifiedDirectionsView
            basemapStyle={basemapStyle}
            key={JSON.stringify([requestedOrigin, requestedDest])}
            initialOriginId={requestedOrigin}
            initialDestId={requestedDest}
            onOpenExplore2D={() => switchTab('explore')}
          />
        )}

        {activeTab === 'vietnam' && (
          <div className="umap-vn-wrap">
            <Suspense fallback={<div className="nx-skeleton m-6 h-[520px] rounded-2xl" />}>
              <Vietnam34MapPage embedded onNavigateDirections={handleNavigateDirections} />
            </Suspense>
          </div>
        )}
      </div>

      <ContributePOIModal
        open={contribOpen}
        onClose={() => setContribOpen(false)}
        initialCenter={contribCenter}
      />
    </div>
  )
}
