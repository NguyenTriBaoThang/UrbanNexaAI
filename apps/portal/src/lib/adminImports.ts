import { http } from './api'

export interface PlaceImportBatch {
  id: string
  source_name: string
  source_sha256: string
  worksheet_name: string
  record_count: number
  quality_summary: Record<string, unknown>
  created_at: string
}

export interface PlaceImportCandidate {
  id: string
  external_id: string
  source_row: number
  name: string
  kind: string
  raw_payload: Record<string, unknown>
  quality_flags: string[]
  review_status: string
  target_poi_id?: string | null
  target_poi_status?: string | null
}

export interface PlacePromotePayload {
  address: string
  latitude: number
  longitude: number
  category: string
  source_uri: string
  source_type: string
  source_label: string
  license: string | null
  fields_covered: string[]
  observed_at: string
  expires_at: string
}

export interface DuplicatePair {
  poi_a: { id: string; name: string }
  poi_b: { id: string; name: string }
  name_similarity: number
}

export interface MergeResult {
  kept_poi_id: string
  hidden_duplicate_id: string
  experiences_relinked: number
  stops_relinked: number
}

export interface CommunityContributionItem {
  id: string
  ingest_id: string
  source_row: number
  review_status: 'pending' | 'approved' | 'rejected'
  target_poi_id: string | null
  quality_flags: string[]
  created_at: string | null
  record: {
    place_name_vi: string
    place_category_l2: string
    main_or_alley: string
    address_short_vi?: string
    address_text_vi_post2025?: string
    latitude: number
    longitude: number
    entrance_lat?: number | null
    entrance_lng?: number | null
    map_url?: string
    review_note?: string
  }
}

export interface CommunityContributionsResponse {
  counts: { total: number; pending: number; approved: number; rejected: number }
  items: CommunityContributionItem[]
}

export interface VerifiedSheetImportResult {
  status: string
  filename: string
  total_rows: number
  approved_promoted: number
  updated_existing: number
  rejected: number
  skipped_pending: number
  errors: string[]
  promoted_pois: Array<{ poi_id: string; name: string; ingest_id: string; is_new: boolean }>
}

export const adminImportsApi = {
  placeImports: async () => (await http.get<PlaceImportBatch[]>('/admin/place-imports')).data,
  candidates: async (batchId: string) =>
    (await http.get<PlaceImportCandidate[]>(`/admin/place-imports/${batchId}/candidates`)).data,
  promote: async (batchId: string, candidateId: string, payload: PlacePromotePayload) =>
    (await http.post(`/admin/place-imports/${batchId}/candidates/${candidateId}/promote`, payload)).data,
  duplicates: async () => (await http.get<DuplicatePair[]>('/admin/duplicates/pois')).data,
  merge: async (keepId: string, duplicateId: string, reason: string) =>
    (await http.post<MergeResult>('/admin/duplicates/pois/merge', { keep_id: keepId, duplicate_id: duplicateId, reason })).data,
  contributions: async (status: 'all' | 'pending' | 'approved' | 'rejected' = 'all', q = '') =>
    (await http.get<CommunityContributionsResponse>('/admin/poi-contributions', { params: { status, q: q || undefined } })).data,
  reviewContribution: async (candidateId: string, action: 'approve' | 'reject', review_note = '') =>
    (await http.post(`/admin/poi-contributions/${candidateId}/review`, { action, review_note })).data,
  importVerifiedSheet: async (filename: string, content_base64: string) =>
    (await http.post<VerifiedSheetImportResult>('/admin/poi-contributions/import-verified', { filename, content_base64 })).data,
}
