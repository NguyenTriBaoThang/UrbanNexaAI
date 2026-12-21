import { http } from './api'

export interface BoundaryManifestItem {
  id: string
  version: string
  source_name: string
  source_uri?: string | null
  license?: string | null
  crs: string
  checksum_sha256: string
  status: string
  summary: Record<string, unknown>
  valid_from?: string | null
  valid_to?: string | null
  published_at?: string | null
}

export interface AdminUnitTreeNode {
  id: string
  code: string
  name: string
  level: 'province' | 'district' | 'ward'
  parent_id: string | null
  version: string
  is_historical: boolean
  status: string
  direct_poi_count: number
  subtree_poi_count: number
  children: AdminUnitTreeNode[]
}

export interface BoundaryPolygonItem {
  id: string
  unit_id: string
  unit_code: string
  unit_name: string
  level: string
  version: string
  crs: string
  bbox: number[]
  area_sqkm: number | null
  is_valid_geom: boolean
  validation_status: string
  geometry: Record<string, unknown>
}

export interface BoundaryIssueItem {
  id: string
  version: string
  unit_id?: string | null
  related_unit_id?: string | null
  issue_type: string
  severity: 'error' | 'warning'
  description: string
  details: Record<string, unknown>
  status: string
  resolution_note?: string | null
  created_at: string
}

export interface BoundaryImpactPreview {
  target_version: string
  target_status: string
  baseline_version?: string | null
  target_unit_count: number
  valid_polygon_count: number
  open_error_issues: number
  open_warning_issues: number
  can_publish: boolean
  total_pois_evaluated: number
  affected_poi_count: number
  projected_counts: { assigned: number; ambiguous: number; outside: number }
  before_by_unit: Record<string, number>
  after_by_unit: Record<string, number>
  sample_changes: Array<{
    poi_id: string
    poi_name: string
    old_unit_code?: string | null
    old_unit_name?: string | null
    old_status?: string | null
    new_unit_code?: string | null
    new_unit_name?: string | null
    new_status: string
    reason?: string | null
  }>
}

export interface H3OverlayUnitSlice {
  unit_id: string
  unit_code: string
  unit_name: string
  intersection_type: 'core' | 'border'
  overlap_ratio: number
}

export interface H3OverlayFeature {
  type: 'Feature'
  id: string
  geometry: { type: 'Polygon'; coordinates: number[][][] }
  properties: {
    h3_cell: string
    res: number
    intersection_type: 'core' | 'border'
    unit_count: number
    units: H3OverlayUnitSlice[]
    poi_count: number
  }
}

export interface H3OverlayResponse {
  boundary_version: string
  res: number
  feature_count: number
  feature_collection: { type: 'FeatureCollection'; features: H3OverlayFeature[] }
}

export interface H3CellDetailResponse {
  cell: string
  res: number
  boundary_version: string
  intersection_type: 'core' | 'border' | 'outside'
  units: H3OverlayUnitSlice[]
  pois: Array<{
    id: string
    name: string
    category: string
    latitude: number
    longitude: number
    h3_r9?: string | null
    verification_status: string
    true_admin_unit_id?: string | null
    true_admin_unit_code?: string | null
    true_admin_unit_name?: string | null
    assignment_status?: string | null
  }>
}

export interface PoiAssignmentItem {
  poi_id: string
  poi_name: string
  latitude: number
  longitude: number
  h3_r9?: string | null
  boundary_version: string
  admin_unit_id?: string | null
  admin_unit_code?: string | null
  admin_unit_name?: string | null
  assignment_status: string
  assignment_reason?: string | null
}

export interface MapWorkPackageItem {
  id: string
  title: string
  boundary_version: string
  scope_type: 'cell_cluster' | 'cell_unit_intersection'
  unit_id?: string | null
  unit_code?: string | null
  unit_name?: string | null
  cell_ids: string[]
  owner_team: string
  owner_user_id?: string | null
  reviewer_id?: string | null
  deadline?: string | null
  status: string
  dispute_note?: string | null
  reassignment_reason?: string | null
  notes: string
  staging_counts: Record<string, number>
  created_at: string
  updated_at: string
  completed_at?: string | null
}

export interface MapStagingRowItem {
  id: string
  package_id: string
  import_format: 'csv' | 'geojson' | 'json'
  source_name: string
  row_number: number
  external_key: string
  raw_payload: Record<string, unknown>
  normalized_fields: Record<string, unknown>
  h3_r9?: string | null
  in_package_scope: boolean
  matched_poi_id?: string | null
  diff_summary: {
    mode: 'new_poi' | 'update_existing'
    changed_fields: string[]
    fields: Record<string, { before: unknown; after: unknown; changed: boolean }>
  }
  validation_errors: string[]
  status: string
  target_poi_id?: string | null
  review_note?: string | null
  created_at: string
}

export interface MapWorkPackageDetail extends MapWorkPackageItem {
  events: Array<{
    id: string
    event_type: string
    actor_id?: string | null
    from_owner?: string | null
    to_owner?: string | null
    note: string
    details: Record<string, unknown>
    created_at: string
  }>
  staging_rows: MapStagingRowItem[]
}

export const adminMapOpsApi = {
  manifests: async () => (await http.get<BoundaryManifestItem[]>('/admin/boundaries/manifests')).data,
  loadPilot: async (includeLegacy = true) =>
    (await http.post('/admin/boundaries/pilot/load', null, { params: { include_legacy: includeLegacy } })).data,
  unitsTree: async (version: string, q = '') =>
    (await http.get<{ version: string; total_units: number; matched_count: number; items: AdminUnitTreeNode[] }>(
      '/admin/boundaries/units/tree',
      { params: { version, ...(q.trim() ? { q: q.trim() } : {}) } },
    )).data,
  polygons: async (version: string, includeInvalid = true) =>
    (await http.get<BoundaryPolygonItem[]>('/admin/boundaries/polygons', { params: { version, include_invalid: includeInvalid } })).data,
  issues: async (version?: string, status = 'open') =>
    (await http.get<BoundaryIssueItem[]>('/admin/boundaries/issues', { params: { ...(version ? { version } : {}), status } })).data,
  resolveIssue: async (issueId: string, status: 'resolved' | 'ignored', note: string) =>
    (await http.post(`/admin/boundaries/issues/${issueId}/resolve`, { status, note })).data,
  previewImpact: async (targetVersion: string, baselineVersion?: string) =>
    (await http.get<BoundaryImpactPreview>('/admin/boundaries/preview-impact', {
      params: { target_version: targetVersion, ...(baselineVersion ? { baseline_version: baselineVersion } : {}) },
    })).data,
  publishManifest: async (version: string, resolutions = [8, 9]) =>
    (await http.post(`/admin/boundaries/manifests/${encodeURIComponent(version)}/publish`, { resolutions })).data,
  rollback: async (targetVersion: string) =>
    (await http.post('/admin/boundaries/rollback', { target_version: targetVersion })).data,
  h3Overlay: async (params: { version: string; zoom?: number; res?: number; intersection_type?: 'core' | 'border' }) =>
    (await http.get<H3OverlayResponse>('/admin/boundaries/h3/overlay', { params })).data,
  h3CellDetail: async (cell: string, version: string) =>
    (await http.get<H3CellDetailResponse>(`/admin/boundaries/h3/cells/${encodeURIComponent(cell)}`, { params: { version } })).data,
  assignments: async (version: string, status?: string) =>
    (await http.get<PoiAssignmentItem[]>('/admin/boundaries/assignments', { params: { version, ...(status ? { status } : {}), limit: 500 } })).data,

  workPackages: async (params?: { version?: string; status?: string }) =>
    (await http.get<MapWorkPackageItem[]>('/admin/boundaries/work-packages', { params })).data,
  createWorkPackage: async (payload: {
    title: string
    boundary_version: string
    scope_type: 'cell_cluster' | 'cell_unit_intersection'
    unit_id?: string | null
    cell_ids: string[]
    owner_team: string
    notes?: string
  }) => (await http.post<MapWorkPackageItem>('/admin/boundaries/work-packages', payload)).data,
  workPackageDetail: async (packageId: string) =>
    (await http.get<MapWorkPackageDetail>(`/admin/boundaries/work-packages/${packageId}`)).data,
  reassignWorkPackage: async (packageId: string, payload: { owner_team: string; note: string }) =>
    (await http.post<MapWorkPackageItem>(`/admin/boundaries/work-packages/${packageId}/reassign`, payload)).data,
  disputeWorkPackage: async (
    packageId: string,
    payload: { action: 'open' | 'resolve'; note: string; resolved_status?: 'open' | 'in_progress' | 'in_review'; new_owner_team?: string | null },
  ) => (await http.post<MapWorkPackageItem>(`/admin/boundaries/work-packages/${packageId}/dispute`, payload)).data,
  importPackageStaging: async (
    packageId: string,
    payload: { format: 'csv' | 'geojson' | 'json'; source_name: string; raw_text: string },
  ) => (await http.post<{
    package_id: string
    format: string
    total_records: number
    imported_count: number
    updated_count: number
    skipped_duplicate_count: number
    invalid_count: number
    row_errors: Array<{ row_number: number; external_key: string; errors: string[] }>
    rows: MapStagingRowItem[]
  }>(`/admin/boundaries/work-packages/${packageId}/staging/import`, payload)).data,
  reviewStagingRow: async (
    packageId: string,
    rowId: string,
    payload: { decision: 'approve_new' | 'approve_update' | 'reject'; note: string },
  ) => (await http.post<MapStagingRowItem>(`/admin/boundaries/work-packages/${packageId}/staging/${rowId}/review`, payload)).data,
  completeWorkPackage: async (packageId: string, note = 'Nghiệm thu gói việc MapOps') =>
    (await http.post(`/admin/boundaries/work-packages/${packageId}/complete`, { note })).data,

  qualityPois: async (version?: string, persist = false) =>
    (await http.get<PoiQualityItem[]>('/admin/boundaries/quality/pois', { params: { ...(version ? { version } : {}), persist } })).data,
  setCellEligibility: async (payload: {
    boundary_version: string
    cell: string
    unit_id?: string | null
    is_eligible: boolean
    exclusion_reason: string
    note?: string
  }) => (await http.post('/admin/boundaries/coverage/eligibility', payload)).data,
  kpiPeriods: async (version?: string) =>
    (await http.get<KPIPeriodItem[]>('/admin/boundaries/kpi/periods', { params: version ? { version } : undefined })).data,
  computeKpiPeriod: async (payload: {
    period_key: string
    boundary_version: string
    starts_at: string
    ends_at: string
    new_cell_weight: number
    close_period: boolean
  }) => (await http.post<KPIPeriodDetail>('/admin/boundaries/kpi/periods', payload)).data,
  adjustKpiEntry: async (periodId: string, entryId: string, delta_points: number, reason: string) =>
    (await http.post(`/admin/boundaries/kpi/periods/${periodId}/entries/${entryId}/adjust`, { delta_points, reason })).data,
  dashboard: async (version: string, unitId?: string, periodId?: string) =>
    (await http.get<MapOpsDashboardResponse>('/admin/boundaries/dashboard', {
      params: { version, ...(unitId ? { unit_id: unitId } : {}), ...(periodId ? { period_id: periodId } : {}) },
    })).data,
  exportReportCsv: async (version: string, periodId?: string) =>
    (await http.get<string>('/admin/boundaries/reports/export.csv', {
      params: { version, ...(periodId ? { period_id: periodId } : {}) },
      responseType: 'text',
    })).data,
}

export interface PoiQualityItem {
  poi_id: string
  poi_name: string
  verification_status: string
  formula_version: string
  total_score: number
  normalized_score: number
  eligible_for_verified: boolean
  counted_as_verified: boolean
  missing_requirements: string[]
  components: Record<string, { score: number; max: number }>
}

export interface CoverageUnitItem {
  unit_id: string
  unit_code: string
  unit_name: string
  level: string
  total_lookup_r9_cells: number
  excluded_r9_cells: number
  excluded_by_reason: Record<string, number>
  eligible_r9_cells: number
  covered_r9_cells: number
  coverage_pct: number
  valid_poi_count: number
}

export interface KPIPeriodItem {
  id: string
  period_key: string
  boundary_version: string
  formula_version: string
  new_cell_weight: number
  starts_at: string
  ends_at: string
  status: 'draft' | 'closed'
  closed_at?: string | null
  summary: Record<string, unknown>
}

export interface KPILeaderboardItem {
  id: string
  actor_key: string
  valid_poi_count: number
  new_covered_cell_count: number
  poi_points: number
  cell_points: number
  manual_adjustment: number
  total_points: number
  explanation: Record<string, unknown>
}

export interface KPIPeriodDetail extends KPIPeriodItem {
  entries: KPILeaderboardItem[]
  adjustment_logs?: Array<{
    id: string
    delta_points: number
    previous_total: number
    new_total: number
    reason: string
    created_at: string
  }>
}

export interface MapOpsDashboardResponse {
  boundary_version: string
  unit_id?: string | null
  as_of: string
  quality_formula_version: string
  catalog_summary: {
    total_active_pois: number
    verified_published_pois: number
    verified_quality_eligible_pois: number
    pending_pois: number
    draft_pois: number
    open_duplicate_candidates: number
  }
  missing_data_summary: {
    ambiguous_admin_pois: number
    outside_admin_pois: number
    missing_verified_evidence_pois: number
    invalid_coordinate_pois: number
  }
  quality_summary: {
    average_score: number
    verified_eligible_count: number
    incomplete_count: number
    items: PoiQualityItem[]
  }
  coverage: {
    boundary_version: string
    denominator_definition: string
    totals: {
      total_lookup_r9_cells: number
      excluded_r9_cells: number
      excluded_by_reason: Record<string, number>
      eligible_r9_cells: number
      covered_r9_cells: number
      coverage_pct: number
      naive_ward_eligible_sum: number
      naive_ward_covered_sum: number
      shared_border_cells_deduped: number
    }
    units: CoverageUnitItem[]
    exclusions: Array<{ cell: string; exclusion_reason: string }>
  }
  heatmap_cells: Array<{
    cell: string
    geometry: { type: 'Polygon'; coordinates: number[][][] }
    intersection_type: string
    unit_codes: string[]
    is_eligible: boolean
    exclusion_reason?: string | null
    total_pois: number
    verified_pois: number
    avg_quality_score: number
    heat_level: 'covered_high' | 'covered_low' | 'uncovered' | 'excluded'
  }>
  team_progress: Array<{
    owner_team: string
    total_packages: number
    completed_packages: number
    disputed_packages: number
    cells_assigned: number
  }>
  kpi: KPIPeriodDetail | null
}

