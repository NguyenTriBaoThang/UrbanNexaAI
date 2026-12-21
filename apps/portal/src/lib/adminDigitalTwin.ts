import { http } from './api'

export interface LandmarkAssetItem {
  glb_id: string
  display_name: string
  poi_id: string | null
  footprint_id: string | null
  uri: string
  versioned_uri: string
  anchor_lat: number
  anchor_lon: number
  altitude_m: number
  heading_deg: number
  pitch_deg: number
  roll_deg: number
  scale_m: number
  lod_min_zoom: number
  lod_mode: 'glb' | 'extrusion'
  version: number
  file_size_bytes: number | null
  glb_valid: boolean
  validation_summary: Record<string, unknown>
  license: string
  source_name: string
  source_url: string | null
  review_status: 'approved' | 'draft' | 'missing' | 'invalid' | 'archived'
  fallback_to_extrusion: boolean
  description: string
  updated_at: string | null
}

export interface TransformVersionRecord {
  id: string
  glb_id: string
  version_number: number
  anchor_lat: number
  anchor_lon: number
  altitude_m: number
  heading_deg: number
  pitch_deg: number
  roll_deg: number
  scale_m: number
  reason: string
  created_by: string | null
  created_at: string | null
}

export interface FootprintQcRow {
  footprint_id: string
  poi_id: string
  poi_name: string
  glb_id: string | null
  height_m: number | null
  height_estimated: boolean
  intersection_m2: number | null
  union_m2: number | null
  iou: number | null
  tier: 'excellent' | 'good' | 'fair' | 'poor' | 'unknown'
  reference_source: string
}

export interface EntranceQcRow {
  entrance_id: string
  poi_id: string
  poi_name: string
  label: string
  access_type: string
  is_primary: boolean
  offset_from_poi_center_m: number
  road_network_status: string
  road_snap_offset_m: number | null
  eta_from_hub_sec: number | null
  qc_status: string
}

export interface BeforeAfterOverlayResponse {
  poi_id: string
  poi_name: string
  publish_authority: string
  draft_version_number: number | null
  before_target: {
    entrance_id: string | null
    latitude: number
    longitude: number
    h3_r9: string
  }
  after_target: {
    latitude: number
    longitude: number
    h3_r9: string
    shift_meters: number
  }
  footprints: Array<{ type: 'Polygon'; coordinates: number[][][] }>
  routes: {
    before: {
      status: string
      duration_sec: number | null
      distance_m: number | null
      geometry: { type: 'LineString'; coordinates: number[][] } | null
    }
    after: {
      status: string
      duration_sec: number | null
      distance_m: number | null
      geometry: { type: 'LineString'; coordinates: number[][] } | null
    }
    eta_delta_sec: number | null
  }
  affected_cells: Array<{
    h3_cell: string
    role: 'old' | 'new'
    geojson: { type: 'Polygon'; coordinates: number[][][] }
  }>
}

export const adminDigitalTwinApi = {
  listAssets: async () => (await http.get<LandmarkAssetItem[]>('/admin/digital-twin/assets')).data,

  listTransformVersions: async (glbId: string) =>
    (await http.get<{ glb_id: string; current_version: number; versions: TransformVersionRecord[] }>(
      `/admin/digital-twin/assets/${encodeURIComponent(glbId)}/versions`,
    )).data,

  updateTransform: async (
    glbId: string,
    payload: {
      anchor_lat: number
      anchor_lon: number
      altitude_m: number
      heading_deg: number
      scale_m: number
      reason: string
    },
  ) => (await http.post(`/admin/digital-twin/assets/${encodeURIComponent(glbId)}/transform`, payload)).data,

  rollbackTransform: async (glbId: string, payload: { target_version_number: number; reason: string }) =>
    (await http.post(`/admin/digital-twin/assets/${encodeURIComponent(glbId)}/rollback`, payload)).data,

  footprintsQc: async () =>
    (await http.get<{
      total_footprints: number
      with_reference_count: number
      unknown_reference_count: number
      mean_iou: number | null
      items: FootprintQcRow[]
    }>('/admin/digital-twin/qc/footprints')).data,

  downloadFootprintsCsv: async () =>
    (await http.get<string>('/admin/digital-twin/qc/footprints.csv', { responseType: 'text' as 'json' })).data,

  entrancesQc: async (mode = 'walking') =>
    (await http.get<{ mode: string; metric_separation_note: string; total_entrances: number; items: EntranceQcRow[] }>(
      '/admin/digital-twin/qc/entrances',
      { params: { mode } },
    )).data,

  beforeAfterOverlay: async (poiId: string, params?: { proposed_lat?: number; proposed_lon?: number; mode?: string }) =>
    (await http.get<BeforeAfterOverlayResponse>(
      `/admin/digital-twin/pois/${encodeURIComponent(poiId)}/before-after`,
      { params },
    )).data,
}
