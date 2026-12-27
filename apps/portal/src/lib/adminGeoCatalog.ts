import { http } from './api'

export interface GeoEntranceView {
  id: string
  poi_id: string
  label: string
  access_type: 'main' | 'pedestrian' | 'dropoff' | 'wheelchair' | 'ticket_gate'
  latitude: number
  longitude: number
  allowed_modes: string[]
  opening_hours: Record<string, unknown>
  priority: number
  wheelchair_accessible: boolean
  is_primary: boolean
  active: boolean
}

export interface GeoCatalogPOI {
  id: string
  resolved_from_alias: string | null
  stable_key: string | null
  name: string
  aliases: string[]
  category: string
  latitude: number
  longitude: number
  address: string
  district: string | null
  admin_unit_id: string | null
  ward_code: string | null
  boundary_version: string | null
  boundary_ambiguous: boolean
  h3_r9: string | null
  h3_r8: string | null
  tags: string[]
  catalog_status: string
  verification_status: string
  evidence_state: string
  published_version: number
  data_revision: number
  data_version: string
  opening_hours: string | null
  open_state: 'open' | 'closed' | 'temporarily_closed' | 'unknown'
  visit_mode: 'FREE_VISIT' | 'BOOKED_SLOT' | 'HYBRID'
  min_price_vnd: number | null
  quality_score: number | null
  quality_version: string | null
  distance_m: number | null
  source_attribution: string | null
  source_url: string | null
  entrances: GeoEntranceView[]
  updated_at: string | null
}

export interface H3CellUnitRef {
  admin_unit_id: string
  code: string
  name: string
  relation_type: 'core' | 'border'
  overlap_ratio: number
}

export interface H3CellSummary {
  h3_cell: string
  resolution: number
  parent_r8: string | null
  center_lat: number
  center_lon: number
  boundary_geojson: { type: 'Polygon'; coordinates: number[][][] }
  relation_type: 'core' | 'border' | 'unindexed'
  admin_units: H3CellUnitRef[]
  published_poi_count: number
  verified_poi_count: number
  open_at_count: number | null
  capacity_ok_count: number | null
  missing_hours_count: number
  missing_entrance_count: number
  avg_quality_score: number | null
}

export interface H3CellsResponse {
  cells: H3CellSummary[]
  resolution: number
  total_unique_pois: number
  catalog_version: string
  boundary_version: string | null
  evaluated_at: string
}

export interface H3CellDetailResponse {
  cell: H3CellSummary
  pois: GeoCatalogPOI[]
  catalog_version: string
  boundary_version: string | null
  evaluated_at: string
}

export interface AdministrativeUnitItem {
  id: string
  code: string
  name: string
  level: string
  parent_id: string | null
  status: string
  valid_from: string | null
  valid_to: string | null
  source_name: string
  has_active_boundary: boolean
  active_boundary_version: string | null
}

export interface BoundaryFeatureCollection {
  type: 'FeatureCollection'
  boundary_version: string | null
  features: Array<{
    type: 'Feature'
    id: string
    properties: {
      admin_unit_id: string
      code: string
      name: string
      level: string
      status: string
      boundary_version: string
      validation_status: string
      source_name: string
      license: string
    }
    geometry: {
      type: 'Polygon' | 'MultiPolygon'
      coordinates: number[][][] | number[][][][]
    }
  }>
}

export interface GeoDashboardSummary {
  catalog_version: string
  boundary_version: string | null
  poi_counts: {
    total_published: number
    draft_or_archived: number
    real_verified: number
    simulated_or_demo: number
    unverified_or_pending: number
  }
  experience_slot_health: {
    total_experiences: number
    experiences_with_active_slots: number
    total_open_slots: number
  }
  missing_field_rates: {
    missing_hours_count: number
    missing_hours_rate: number
    missing_entrance_count: number
    missing_entrance_rate: number
    missing_address_count: number
    missing_address_rate: number
    missing_source_count: number
    missing_source_rate: number
    boundary_ambiguous_count: number
  }
  queues: {
    pending_poi_versions: number
    pending_duplicate_candidates: number
    open_mapops_tasks: number
    pending_outbox_events: number
  }
  spatial_coverage: {
    boundary_version: string | null
    denominator_definition: string
    units: Array<{
      admin_unit_id: string
      ward_code: string
      ward_name: string
      valid_r9_cells: number
      eligible_r9_cells: number
      excluded_r9_cells: number
      exclusion_reasons: string[]
      coverage_ratio: number
    }>
    overall_deduplicated: {
      valid_r9_cells: number
      eligible_r9_cells: number
      excluded_r9_cells: number
      coverage_ratio: number
    }
  }
}

export interface ImpactPreviewResult {
  poi_id: string
  spatial_shift: {
    old_coordinates: [number, number]
    new_coordinates: [number, number]
    shift_meters: number
    old_h3_r9: string
    new_h3_r9: string
    cell_changed: boolean
  }
  routing_eta_preview: {
    mode: string
    reference_origin: { id: string; latitude: number; longitude: number }
    before_status: string
    after_status: string
    duration_sec_before: number | null
    duration_sec_after: number | null
    eta_delta_sec: number | null
    distance_m_before: number | null
    distance_m_after: number | null
    distance_delta_m: number | null
    reason: string
  }
  dependents: {
    poi_id: string
    dependent_itinerary_count: number
    dependent_itinerary_ids: string[]
    confirmed_booking_count: number
    confirmed_booking_ids: string[]
    pending_booking_count: number
  }
}

export interface POIVersionRecord {
  id: string
  poi_id: string
  version_number: number
  status: string
  catalog_version: string
  reason: string
  diff_from_prev: Record<string, unknown>
  snapshot: Record<string, unknown>
  created_by: string | null
  approved_by: string | null
  created_at: string | null
}

export interface DuplicateCandidateItem {
  id: string
  score: number
  score_breakdown: Record<string, number | string>
  distance_m: number
  cross_border: boolean
  classification: 'likely_duplicate' | 'same_building_distinct' | 'distinct_branch' | 'uncertain'
  status: 'pending' | 'merged' | 'kept_separate' | 'split'
  canonical_poi_id: string | null
  review_note: string
  poi_a: {
    id: string
    name: string
    category: string
    address: string
    ward_code: string | null
    latitude: number
    longitude: number
    h3_r9: string | null
  }
  poi_b: {
    id: string
    name: string
    category: string
    address: string
    ward_code: string | null
    latitude: number
    longitude: number
    h3_r9: string | null
  }
}

export interface SpatialTaskItem {
  id: string
  title: string
  scope_type: 'h3_cluster' | 'cell_unit_intersection' | 'poi_record'
  scope_key: string
  h3_cells: string[]
  admin_unit_id: string | null
  poi_id: string | null
  boundary_version: string
  border_rule: string
  missing_fields_focus: string[]
  assignee_id: string | null
  reviewer_id: string | null
  priority: number
  priority_breakdown: Record<string, number>
  status: 'open' | 'in_progress' | 'in_review' | 'completed' | 'cancelled'
  deadline: string | null
  audit_trail: Array<Record<string, unknown>>
  created_at: string | null
}

export interface KpiReportResponse {
  period_key: string
  boundary_version: string
  locked: boolean
  leaderboard: Array<{
    actor_id: string
    approved_pois_count: number
    avg_quality_score: number
    new_covered_cells_count: number
    kpi_score: number
    explanation: Record<string, unknown>
  }>
}

export const adminGeoCatalogApi = {
  /** Unlike the public /catalog/pois, this also returns hidden, draft, rejected and pending places. */
  searchPois: async (params?: { id?: string; q?: string; admin_unit_id?: string; page?: number; page_size?: number }) =>
    (await http.get<{ items: GeoCatalogPOI[]; total: number; catalog_version: string; boundary_version: string | null }>(
      '/admin/geo-catalog/pois',
      { params },
    )).data,

  listH3Cells: async (params?: { resolution?: number; zoom?: number; admin_unit_id?: string; include_empty?: boolean }) =>
    (await http.get<H3CellsResponse>('/h3/cells', { params })).data,

  getH3CellDetail: async (cellId: string) =>
    (await http.get<H3CellDetailResponse>(`/h3/cells/${encodeURIComponent(cellId)}`)).data,

  listUnits: async (status?: string) =>
    (await http.get<AdministrativeUnitItem[]>('/boundaries/units', { params: status ? { status } : undefined })).data,

  getBoundariesGeoJson: async (boundaryVersion?: string) =>
    (await http.get<BoundaryFeatureCollection>('/boundaries/geojson', {
      params: boundaryVersion ? { boundary_version: boundaryVersion } : undefined,
    })).data,

  dashboard: async () => (await http.get<GeoDashboardSummary>('/admin/geo-catalog/dashboard')).data,

  seedPilotBoundaries: async () => (await http.post('/admin/geo-catalog/boundaries/seed-pilot')).data,

  rebuildLookup: async (boundaryVersion?: string) =>
    (await http.post('/admin/geo-catalog/boundaries/rebuild-lookup', null, {
      params: boundaryVersion ? { boundary_version: boundaryVersion } : undefined,
    })).data,

  saveDraft: async (payload: {
    poi_id?: string | null
    expected_revision?: number | null
    name: string
    aliases?: string[]
    source_attribution?: string
    category: string
    latitude: number
    longitude: number
    address: string
    description?: string
    opening_hours?: string | null
    ticket_info?: string | null
    tags?: string[]
    source_url?: string | null
    reason?: string
  }) => (await http.post('/admin/geo-catalog/pois/draft', payload)).data,

  previewImpact: async (poiId: string, params?: { proposed_lat?: number; proposed_lon?: number; mode?: string }) =>
    (await http.get<ImpactPreviewResult>(`/admin/geo-catalog/pois/${encodeURIComponent(poiId)}/impact-preview`, { params })).data,

  publishPoi: async (poiId: string, payload: { expected_revision: number; version_number?: number; reason: string }) =>
    (await http.post(`/admin/geo-catalog/pois/${encodeURIComponent(poiId)}/publish`, payload)).data,

  rollbackPoi: async (poiId: string, payload: { target_version_number: number; expected_revision: number; reason: string }) =>
    (await http.post(`/admin/geo-catalog/pois/${encodeURIComponent(poiId)}/rollback`, payload)).data,

  listVersions: async (poiId: string) =>
    (await http.get<{ poi_id: string; published_version: number; data_revision: number; versions: POIVersionRecord[] }>(
      `/admin/geo-catalog/pois/${encodeURIComponent(poiId)}/versions`,
    )).data,

  createEntrance: async (
    poiId: string,
    payload: {
      label: string
      access_type: 'main' | 'pedestrian' | 'dropoff' | 'wheelchair' | 'ticket_gate'
      latitude: number
      longitude: number
      wheelchair_accessible?: boolean
      is_primary?: boolean
    },
  ) => (await http.post(`/admin/geo-catalog/pois/${encodeURIComponent(poiId)}/entrances`, payload)).data,

  deleteEntrance: async (entranceId: string) =>
    (await http.delete(`/admin/geo-catalog/entrances/${encodeURIComponent(entranceId)}`)).data,

  processOutbox: async () =>
    (await http.post<{
      processed_count: number
      cache_entries_invalidated: number
      affected_itinerary_ids: string[]
      preserved_confirmed_booking_ids: string[]
    }>('/admin/geo-catalog/outbox/process')).data,

  listDuplicates: async (params?: { status?: string; cross_border_only?: boolean }) =>
    (await http.get<{ items: DuplicateCandidateItem[] }>('/admin/geo-catalog/duplicates', { params })).data,

  scanDuplicates: async (payload: { radius_m: number; min_score: number }) =>
    (await http.post<{ pairs_evaluated: number; candidates_created: number; cross_border_candidates: number }>(
      '/admin/geo-catalog/duplicates/scan',
      payload,
    )).data,

  decideDuplicate: async (
    candidateId: string,
    payload: { decision: 'merge' | 'keep_both' | 'split'; canonical_poi_id?: string; note?: string },
  ) => (await http.post(`/admin/geo-catalog/duplicates/${encodeURIComponent(candidateId)}/decide`, payload)).data,

  listTasks: async (status?: string) =>
    (await http.get<{ items: SpatialTaskItem[] }>('/admin/geo-catalog/tasks', {
      params: status ? { status } : undefined,
    })).data,

  createTask: async (payload: {
    title: string
    scope_type: 'h3_cluster' | 'cell_unit_intersection' | 'poi_record'
    h3_cells: string[]
    admin_unit_id?: string | null
    poi_id?: string | null
    border_rule?: 'dominant_overlap' | 'explicit_intersection' | 'primary_ward'
    missing_fields_focus?: string[]
  }) => (await http.post('/admin/geo-catalog/tasks', payload)).data,

  updateTask: async (taskId: string, payload: { status?: SpatialTaskItem['status']; note?: string }) =>
    (await http.patch(`/admin/geo-catalog/tasks/${encodeURIComponent(taskId)}`, payload)).data,

  importStagingPackage: async (payload: {
    source_name: string
    task_id?: string | null
    records: Array<{
      external_id: string
      name: string
      category: string
      latitude: number | null
      longitude: number | null
      address: string
      opening_hours?: string | null
      price_vnd?: number | null
      source_url?: string | null
      license?: string | null
    }>
  }) => (await http.post('/admin/geo-catalog/imports/staging', payload)).data,

  kpiReport: async (periodKey = '2026-12') =>
    (await http.get<KpiReportResponse>('/admin/geo-catalog/kpi', { params: { period_key: periodKey } })).data,

  runBenchmark: async () =>
    (await http.get<Record<string, unknown>>('/admin/geo-catalog/benchmark', { params: { iterations: 8 } })).data,

  downloadCsv: async () =>
    (await http.get<string>('/admin/geo-catalog/export.csv', { responseType: 'text' as 'json' })).data,
}
