import { landmarkHue } from '../categories'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Map3DLandmarkViewer } from '../components/3d/Map3DLandmarkViewer'
import { Map3DGuidePanel } from '../components/3d/Map3DGuidePanel'
import { Walkthrough3D } from '../components/3d/Walkthrough3D'
import { getInteriorSceneByLandmarkId } from '../components/3d/interiorRegistry'
import { DigitalTwinWorkspace } from '../components/map/DigitalTwinWorkspace'
import { DEFAULT_CALIBRATIONS, type ModelCalibration } from '../components/3d/landmark/types'
import { api } from '../api/client'
import { useAuth } from '../auth'
import { useTranslation } from '../i18n'
import { useTripField } from '../journey'
import { useSharedSelection } from '../lib/sharedState'
import type { TwinAsset } from '../lib/digitalTwinEngine'

const HIDDEN_LANDMARK_IDS = new Set(['gyeongbokgung'])

export function Map3DPage() {
  const { user, loading: authLoading } = useAuth()
  const { t } = useTranslation()
  const [search] = useSearchParams()
  const requestedLandmark = search.get('landmark')
  const previewJobId = search.get('meshyPreview') || undefined
  const [draft, setDraft] = useState<ModelCalibration | null>(null)
  const [draftError, setDraftError] = useState('')
  const { selectPOI } = useSharedSelection()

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

  const [selectedLandmark, setSelectedLandmark] = useTripField('modelId')
  const [landmarks, setLandmarks] = useState<Record<string, ModelCalibration>>(DEFAULT_CALIBRATIONS)
  const [approvedAssets, setApprovedAssets] = useState<TwinAsset[]>([])
  const [walkOpen, setWalkOpen] = useState(false)

  useEffect(() => {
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
      setLandmarks(next)
      setSelectedLandmark((current) =>
        requestedLandmark &&
        !HIDDEN_LANDMARK_IDS.has(requestedLandmark) &&
        Object.prototype.hasOwnProperty.call(next, requestedLandmark)
          ? requestedLandmark
          : current && !HIDDEN_LANDMARK_IDS.has(current) && next[current]
            ? current
            : 'nhathoducba',
      )
    })
    return () => {
      active = false
    }
  }, [setSelectedLandmark, requestedLandmark])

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

  const safeSelectedLandmark = HIDDEN_LANDMARK_IDS.has(selectedLandmark) ? 'nhathoducba' : selectedLandmark
  const selectedAsset = linkedLandmarks.find((a) => a.glb_id === safeSelectedLandmark)
  const selectedCalibration = landmarks[safeSelectedLandmark] ?? DEFAULT_CALIBRATIONS.nhathoducba
  const activeInteriorScene = getInteriorSceneByLandmarkId(safeSelectedLandmark)
  const canWalkthrough = Boolean(activeInteriorScene)
  const selectedPoiId = selectedAsset?.poi_id ?? selectedCalibration.poi_id ?? null

  const handleChooseLandmark = (glbId: string) => {
    setWalkOpen(false)
    setSelectedLandmark(glbId)
    const matchedAsset = approvedAssets.find((a) => a.glb_id === glbId)
    const poiId = matchedAsset?.poi_id ?? landmarks[glbId]?.poi_id ?? null
    if (poiId) {
      selectPOI(poiId)
    }
  }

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
                state={{ from: `/map-3d?${search.toString()}` }}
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

  return (
    <div className="map3d-page">
      <header className="map3d-head">
        <h1>{t('map3d.title')}</h1>
        <div className="map3d-signs" role="group" aria-label={t('map3d.landmarks')}>
          {landmarkIds.map((id) => {
            const landmark = landmarks[id] ?? DEFAULT_CALIBRATIONS[id]
            return landmark && (
              <button key={id} type="button" className="plate" data-hue={landmarkHue[id]} aria-pressed={selectedLandmark === id} onClick={() => handleChooseLandmark(id)}>
                {landmark.display_name}
              </button>
            )
          })}
        </div>
        {selectedPoiId && <Link to={`/places/${selectedPoiId}`}>{t('map3d.placePage')}</Link>}
      </header>

      {selectedLandmark.startsWith('meshy-') && (
        <p className="twin-note">{t('map3d.modelCalibrating')}</p>
      )}

      <DigitalTwinWorkspace
        onSelectLandmarkModel={handleChooseLandmark}
        render3DCanvas={() => (
          <div className="relative h-full min-h-[640px] w-full">
            {canWalkthrough && !walkOpen && (
              <button
                type="button"
                onClick={() => setWalkOpen(true)}
                className="btn-mark map-enter absolute right-4 top-4 z-30"
              >
                {activeInteriorScene
                  ? selectedLandmark === 'nhathoducba'
                    ? t('map3d.walkthroughCathedral')
                    : `Vào bên trong 3D · ${selectedCalibration.display_name}`
                  : t('map3d.walkthroughPalace')}
              </button>
            )}
            <Map3DLandmarkViewer
              modelId={selectedLandmark}
              defaultCalibration={selectedCalibration}
              onEnterInside={canWalkthrough ? () => setWalkOpen(true) : undefined}
              className="h-full min-h-[640px] w-full"
            />
            <Map3DGuidePanel landmark={selectedCalibration} modelId={selectedLandmark} />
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
        )}
      />
    </div>
  )
}
