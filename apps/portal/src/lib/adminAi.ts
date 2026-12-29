import { http } from './api'

export type AiTargetSet = {
  experiences: Array<{ id: string; title: string }>
  itineraries: Array<{ id: string; planned_date: string | null; created_at: string }>
}
export type PromptManifest = { suite: string; version: string; prd_version: string; effective_date: string; prompt_ids: string[] }
export type LocalModelStatus = {
  configured: boolean; loaded: boolean; deployment_allowed: boolean
  model_version: string | null; block_reason: string | null; dataset_status?: string
}
export type FloodModelStatus = LocalModelStatus & { demo_mode?: boolean | null; error?: string | null }
export type MlStatus = { experience_ranker: LocalModelStatus; flood_risk_model: FloodModelStatus }

export type WeatherAdvisoryPayload = {
  rain_mm_per_hour: number
  aqi_pm25: number
  temperature_c: number
  children_in_group: boolean
  observed_at: string
}
export type CurrentWeatherData = {
  rain_mm_per_hour: number
  aqi_pm25: number
  pm25_ug_m3: number | null
  temperature_c: number
  observed_at: string
  timezone: string
  source: string
  weather_source_url: string
  air_quality_source_url: string
  attribution: string
  location: { name: string; latitude: number; longitude: number }
}

export type FloodSample = { edge_id: string; decision_time: string; horizon_min: number; region: string; road_class: string; [key: string]: string | number }
export type FloodPrediction = {
  edge_id: string; decision_time: string; horizon_min: number; probability: number; risk_state: string
  coverage_ratio: number | null; model_version: string; is_verified_observation: false
}
export type FloodRiskResponse = { model_version: string | null; predictions: FloodPrediction[]; safety_note?: string }

export type AssistantRunStatus = 'running' | 'done' | 'failed' | 'stopped'
export type AssistantRun = {
  id: string; kind: 'plan' | 'message'; status: AssistantRunStatus; message: string; guest: boolean; trip_id: number | null
  model: string | null; tokens_in: number; tokens_out: number; duration_ms: number; created_at: string
}
type Text = { vi: string; en: string }
/** What the visitor's screen received, with places cut down to their names. */
export type AssistantEvent = { at_ms: number } & (
  | { type: 'step'; id: string; status: 'running' | 'done' | 'failed'; label: Text; detail?: Text; ms?: number }
  | { type: 'understood'; text: string; facts: Array<Text & { field: string; said: boolean }> }
  | { type: 'options'; options: Array<{ title: string; missing: string[]; checks: Array<Text & { ok: boolean }>; stops: string[][] }> }
  | { type: 'itinerary'; stops: string[][]; version: number | null }
  | { type: 'places'; places: string[] }
  | { type: 'answer' | 'confirm_replan'; text: string }
  | { type: 'ask'; questions: unknown[] }
  | { type: 'error'; code: string; vi: string; en: string }
)

export const adminAiApi = {
  assistantRuns: async (params: { status?: AssistantRunStatus; before?: string; limit: number }) =>
    (await http.get<AssistantRun[]>('/assistant/runs', { params })).data,
  assistantRun: async (id: string) => (await http.get<AssistantRun & { steps: AssistantEvent[] }>(`/assistant/runs/${id}`)).data,
  targets: async () => (await http.get<AiTargetSet>('/admin/ai/targets')).data,
  promptCatalog: async () => (await http.get<PromptManifest>('/ai/prompts')).data,
  mlStatus: async () => (await http.get<MlStatus>('/ml/status')).data,
  tagExperience: async (experienceId: string, additional_context: string) =>
    (await http.post<unknown>(`/experiences/${experienceId}/ai-tag`, { additional_context })).data,
  compareIntent: async (experience_a_id: string, experience_b_id: string) =>
    (await http.post<unknown>('/ai/intent-similarity', { experience_a_id, experience_b_id })).data,
  weatherAdvisory: async (itineraryId: string, payload: WeatherAdvisoryPayload) =>
    (await http.post<unknown>(`/itineraries/${itineraryId}/weather-advisory`, payload)).data,
  itineraryWeatherData: async (itineraryId: string) =>
    (await http.get<CurrentWeatherData>(`/itineraries/${itineraryId}/weather-data`)).data,
  predictFloodRisk: async (samples: FloodSample[]) =>
    (await http.post<FloodRiskResponse>('/ml/flood-risk', { samples })).data,
}

/** The API reports model status in English; show the known messages in Vietnamese and pass anything else through. */
const MODEL_MESSAGES: Record<string, string> = {
  'Flood artifact files are missing or incomplete.': 'Thiếu hoặc chưa đủ file model dự báo ngập.',
  'No complete ML bundle is installed; the built-in rule baseline is active.': 'Chưa cài bộ model ML đầy đủ; đang dùng baseline theo quy tắc có sẵn.',
  'Bootstrap pilot is disabled. Set ENABLE_BOOTSTRAP_RANKER=true only for an explicit experimental pilot.': 'Pilot bootstrap đang tắt. Chỉ đặt ENABLE_BOOTSTRAP_RANKER=true khi chạy thử nghiệm có chủ đích.',
  'Weak-label experiment artifacts are never deployable.': 'Artifact thử nghiệm với nhãn yếu không bao giờ được triển khai.',
  'Ranker metadata explicitly marks this artifact non-deployable.': 'Metadata của ranker đánh dấu artifact này không được triển khai.',
  'ML requires dataset_status=verified_human_labeled and deployment_eligible=true.': 'ML yêu cầu dataset_status=verified_human_labeled và deployment_eligible=true.',
  'The ML bundle failed to load; the built-in rule baseline is active.': 'Không nạp được bộ model ML; đang dùng baseline theo quy tắc có sẵn.',
}
export const modelMessage = (text: string | null | undefined) => (text ? MODEL_MESSAGES[text] ?? text : text)
