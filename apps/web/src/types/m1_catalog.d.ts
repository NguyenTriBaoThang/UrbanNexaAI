export type CatalogOpenState = 'open' | 'closed' | 'temporarily_closed' | 'unknown'
export type CatalogVisitMode = 'FREE_VISIT' | 'BOOKED_SLOT' | 'HYBRID'
export type H3RelationType = 'core' | 'border' | 'unindexed'

export interface M1EntranceView {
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

export interface M1CatalogPOIItem {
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
  open_state: CatalogOpenState
  visit_mode: CatalogVisitMode
  min_price_vnd: number | null
  quality_score: number | null
  quality_version: string | null
  distance_m: number | null
  source_attribution: string | null
  source_url: string | null
  entrances: M1EntranceView[]
  updated_at: string | null
}

export interface M1H3CellUnitRef {
  admin_unit_id: string
  code: string
  name: string
  relation_type: 'core' | 'border'
  overlap_ratio: number
}

export interface M1H3CellSummary {
  h3_cell: string
  resolution: number
  parent_r8: string | null
  center_lat: number
  center_lon: number
  boundary_geojson: Record<string, unknown>
  relation_type: H3RelationType
  admin_units: M1H3CellUnitRef[]
  published_poi_count: number
  verified_poi_count: number
  open_at_count: number | null
  capacity_ok_count: number | null
  missing_hours_count: number
  missing_entrance_count: number
  avg_quality_score: number | null
}
