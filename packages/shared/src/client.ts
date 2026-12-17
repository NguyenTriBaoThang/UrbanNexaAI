import type {
  ApiErrorDetail,
  ApiErrorEnvelope,
  GeoVizCalibration,
  MatrixResult,
  PagedResponse,
  PlanPreviewContract,
  POISummary,
  RouteRequest as LegacyMatrixRequest,
  Routing,
} from './contracts'

export interface HealthResponse {
  status: string
}

export interface ReadinessResponse {
  status: string
  database: string
  redis: string
  timezone?: string
}

export interface PaginationQuery {
  limit?: number
  offset?: number
  cursor?: string | null
}

export interface RequestOptions {
  requestId?: string
  traceId?: string
  idempotencyKey?: string
  signal?: AbortSignal
  timeoutMs?: number
  headers?: Record<string, string>
  query?: Record<string, string | number | boolean | null | undefined>
}

export interface ApiClientConfig {
  baseUrl?: string
  credentials?: RequestCredentials
  defaultTimeoutMs?: number
  defaultHeaders?: Record<string, string>
  getAccessToken?: () => string | null | undefined | Promise<string | null | undefined>
  fetchImpl?: typeof fetch
}

export class UrbanNexaApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string
  readonly traceId?: string
  readonly details: ApiErrorDetail[]
  readonly diagnostics?: Record<string, unknown>

  constructor(
    status: number,
    code: string,
    message: string,
    requestId: string,
    details: ApiErrorDetail[] = [],
    diagnostics?: Record<string, unknown>,
    traceId?: string,
  ) {
    super(message)
    this.name = 'UrbanNexaApiError'
    this.status = status
    this.code = code
    this.requestId = requestId
    this.traceId = traceId
    this.details = details
    this.diagnostics = diagnostics
  }
}

export function isApiErrorEnvelope(payload: unknown): payload is ApiErrorEnvelope {
  if (!payload || typeof payload !== 'object' || !('error' in payload)) return false
  const err = (payload as { error?: unknown }).error
  return Boolean(err && typeof err === 'object' && 'code' in err && 'message' in err)
}

export function generateRequestId(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') {
    return globalThis.crypto.randomUUID()
  }
  return `unx-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

export function generateTraceId(): string {
  return generateRequestId().replace(/-/g, '')
}

export class UrbanNexaApiClient {
  private readonly baseUrl: string
  private readonly credentials: RequestCredentials
  private readonly defaultTimeoutMs: number
  private readonly defaultHeaders: Record<string, string>
  private readonly getAccessToken?: ApiClientConfig['getAccessToken']
  private readonly fetchFn: typeof fetch

  constructor(config: ApiClientConfig = {}) {
    this.baseUrl = (config.baseUrl ?? '/api').replace(/\/+$/, '')
    this.credentials = config.credentials ?? 'include'
    this.defaultTimeoutMs = config.defaultTimeoutMs ?? 30_000
    this.defaultHeaders = { ...(config.defaultHeaders ?? {}) }
    this.getAccessToken = config.getAccessToken
    this.fetchFn = config.fetchImpl ?? globalThis.fetch.bind(globalThis)
  }

  private buildUrl(path: string, query?: RequestOptions['query']): string {
    const cleanPath = path.startsWith('/') ? path : `/${path}`
    const prefix = path.startsWith('/health') || path.startsWith('/ready') ? this.baseUrl.replace(/\/api$/, '') : this.baseUrl
    const raw = `${prefix}${cleanPath}`
    if (!query) return raw
    const params = new URLSearchParams()
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null) params.set(k, String(v))
    }
    const qs = params.toString()
    return qs ? `${raw}?${qs}` : raw
  }

  async request<T>(method: string, path: string, body?: unknown, options: RequestOptions = {}): Promise<T> {
    const requestId = options.requestId ?? generateRequestId()
    const traceId = options.traceId ?? generateTraceId()
    const headers: Record<string, string> = {
      Accept: 'application/json',
      'X-Request-ID': requestId,
      'X-Trace-ID': traceId,
      ...this.defaultHeaders,
      ...(options.headers ?? {}),
    }

    if (options.idempotencyKey) {
      headers['Idempotency-Key'] = options.idempotencyKey
    }

    if (this.getAccessToken) {
      const token = await this.getAccessToken()
      if (token && !headers.Authorization) {
        headers.Authorization = `Bearer ${token}`
      }
    }

    if (body !== undefined) {
      headers['Content-Type'] = 'application/json'
    }

    const controller = new AbortController()
    const timeoutMs = options.timeoutMs ?? this.defaultTimeoutMs
    const timer = timeoutMs > 0 ? setTimeout(() => controller.abort(), timeoutMs) : null
    if (options.signal) {
      options.signal.addEventListener('abort', () => controller.abort(), { once: true })
    }

    try {
      const response = await this.fetchFn(this.buildUrl(path, options.query), {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
        credentials: this.credentials,
        signal: controller.signal,
      })

      const responseRequestId = response.headers.get('x-request-id') ?? requestId
      const responseTraceId = response.headers.get('x-trace-id') ?? traceId
      const text = await response.text()
      const parsed: unknown = text ? JSON.parse(text) : null

      if (!response.ok) {
        if (isApiErrorEnvelope(parsed)) {
          const { code, message, details, diagnostics, request_id } = parsed.error
          throw new UrbanNexaApiError(
            response.status,
            code,
            message,
            request_id || responseRequestId,
            details ?? [],
            diagnostics,
            responseTraceId,
          )
        }
        throw new UrbanNexaApiError(
          response.status,
          'HTTP_ERROR',
          `Request failed with status ${response.status}`,
          responseRequestId,
          [],
          undefined,
          responseTraceId,
        )
      }

      return parsed as T
    } finally {
      if (timer !== null) clearTimeout(timer)
    }
  }

  getHealth(options?: RequestOptions): Promise<HealthResponse> {
    return this.request<HealthResponse>('GET', '/health', undefined, options)
  }

  getReady(options?: RequestOptions): Promise<ReadinessResponse> {
    return this.request<ReadinessResponse>('GET', '/ready', undefined, options)
  }

  listPois(query?: PaginationQuery & { category?: string; district?: string }, options?: RequestOptions): Promise<POISummary[] | PagedResponse<POISummary>> {
    return this.request<POISummary[] | PagedResponse<POISummary>>('GET', '/pois', undefined, {
      ...options,
      query: { ...(query ?? {}), ...(options?.query ?? {}) },
    })
  }

  getPoi(poiId: string, options?: RequestOptions): Promise<POISummary> {
    return this.request<POISummary>('GET', `/pois/${encodeURIComponent(poiId)}`, undefined, options)
  }

  listGeoVizCalibrations(options?: RequestOptions): Promise<{ models: GeoVizCalibration[] }> {
    return this.request<{ models: GeoVizCalibration[] }>('GET', '/models-3d/calibration', undefined, options)
  }

  computeRoute(payload: Routing.RouteRequest, options?: RequestOptions): Promise<Routing.RouteResult> {
    return this.request<Routing.RouteResult>('POST', '/routing/route', payload, options)
  }

  // Matrix execution is still mock-only. Keep the M0 overload for existing clients.
  computeRouteMatrix(payload: Routing.MatrixRequest, options?: RequestOptions): Promise<Routing.MatrixResult>
  computeRouteMatrix(payload: LegacyMatrixRequest, options?: RequestOptions): Promise<MatrixResult>
  computeRouteMatrix(payload: Routing.MatrixRequest | LegacyMatrixRequest, options?: RequestOptions) {
    return this.request<Routing.MatrixResult | MatrixResult>('POST', '/routing/matrix', payload, options)
  }

  previewPlan(payload: Record<string, unknown>, options?: RequestOptions): Promise<PlanPreviewContract> {
    return this.request<PlanPreviewContract>('POST', '/itineraries/preview', payload, options)
  }
}

export function createApiClient(config: ApiClientConfig = {}): UrbanNexaApiClient {
  return new UrbanNexaApiClient(config)
}
