import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Activity, AlertCircle, CheckCircle2, CreditCard, Map as MapIcon, Mic, Plug, Save, Settings2, Sparkles, Star, Trash2, UserCheck } from 'lucide-react'
import { Alert, Badge, Button, Card, Drawer, EmptyState, Field, IconButton, Input, PageHeader, Select, Spinner, useToast } from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { formatDate } from '../../lib/format'
import { usePortalDisplay } from '../../components/PortalShell'
import { integrationsApi, type IntegrationField, type IntegrationGroup, type IntegrationStatus } from '../../lib/adminOps'

const ICONS: Record<string, typeof Plug> = { payments: CreditCard, routing: MapIcon, ai: Sparkles, voice: Mic, google_oauth: UserCheck, google_places: Star }
const STATUS: Record<IntegrationStatus, { label: string; tone: 'green' | 'amber' | 'gray' }> = {
  active: { label: 'Đang hoạt động', tone: 'green' },
  incomplete: { label: 'Thiếu cấu hình', tone: 'amber' },
  inactive: { label: 'Chưa cấu hình', tone: 'gray' },
}

const HINTS: Record<string, string> = {
  api_key: 'Khóa Google Cloud đã bật Places API (New). Hệ thống chỉ đọc điểm sao công khai và dừng gọi khi đạt hạn mức hằng tháng (mặc định 900 lượt, trong hạn mức miễn phí).',
  goong_api_key: 'Khóa loại API Key dùng để tính tuyến đường và tìm tọa độ (Geocoding).',
  goong_maptiles_key: 'Khóa loại Maptiles Key từ account.goong.io để tải bản đồ nền và lớp 3D.',
  gemini_api_key: 'Lấy Gemini API Key từ Google AI Studio (aistudio.google.com).',
  openai_api_key: 'Khóa OpenAI API (bắt đầu bằng sk-…) hoặc khóa của endpoint tương thích.',
  vnpay_tmn_code: 'Mã Terminal ID (TMN Code) do VNPay cấp cho Merchant.',
  momo_return_url: 'Phải là HTTPS công khai, kết thúc bằng /api/payments/momo/return.',
  momo_ipn_url: 'Phải là HTTPS công khai, kết thúc bằng /api/payments/momo/ipn.',
  vnpay_return_url: 'Phải là HTTPS công khai, kết thúc bằng /api/payments/vnpay/return.',
  vnpay_ipn_url: 'Phải là HTTPS công khai, kết thúc bằng /api/payments/vnpay/ipn.',
  client_id: 'OAuth 2.0 Client ID từ Google Cloud Console (APIs & Services > Credentials).',
}

const choicesFor = (key: string): Array<[string, string]> | null =>
  key.endsWith('environment') ? [['sandbox', 'Sandbox (thử nghiệm)'], ['production', 'Production (thật)']] : key === 'geocoding_provider' ? [['goong', 'Goong']] : null

type TestResult = { ok: boolean; message: string; detail?: string }

export function AdminIntegrationsPage() {
  const { locale } = usePortalDisplay()
  const en = locale === 'en'
  const tr = (vi: string, english: string) => en ? english : vi
  const title = (item: IntegrationGroup) => item.service === 'voice' ? tr('Nhận dạng giọng nói', 'Speech recognition')
    : item.service === 'ai' ? tr('Trợ lý AI', 'AI assistant') : item.title
  const description = (item: IntegrationGroup) => item.service === 'ai'
    ? tr('Chọn mô hình cho hội thoại và các tác vụ AI dùng chung.', 'Choose the model for chat and shared AI workflows.')
    : item.service === 'voice'
      ? tr('Chọn mô hình chuyển lời nói tiếng Việt thành văn bản cho Chat.', 'Choose how Chat transcribes Vietnamese speech.')
      : item.description
  const toast = useToast()
  const [groups, setGroups] = useState<IntegrationGroup[] | null>(null)
  const [loadError, setLoadError] = useState('')
  const [openService, setOpenService] = useState<string | null>(null)
  const [provider, setProvider] = useState('')            // provider chosen in the drawer (not saved until "Lưu")
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState<string | null>(null)
  const [results, setResults] = useState<Record<string, TestResult>>({})

  const load = useCallback(async () => {
    try {
      setGroups(await integrationsApi.list())
      setLoadError('')
    } catch (err) {
      setGroups((current) => current ?? [])
      const status = (err as { response?: { status?: number } })?.response?.status
      setLoadError(`${errorMessage(err)}${status === 500 ? ' Có thể database chưa chạy migration: chạy `alembic upgrade head` trong apps/api rồi tải lại.' : ''}`)
    }
  }, [])
  useEffect(() => { void load() }, [load])

  const group = groups?.find((item) => item.service === openService) ?? null
  const byKey = useMemo(() => new Map((group?.fields ?? []).map((field) => [field.key, field])), [group])

  const open = (item: IntegrationGroup) => {
    // Secret values are never returned: secret drafts always start empty.
    const next: Record<string, string> = {}
    for (const field of item.fields) next[field.key] = field.secret ? '' : field.value || (choicesFor(field.key)?.[0][0] ?? '')
    setDrafts(next)
    setProvider(item.active_provider ?? '')
    setOpenService(item.service)
  }

  // Which keys the drawer shows depends on the selected provider, so adding a provider needs no UI change.
  const shownKeys = useMemo(() => {
    if (!group) return []
    const chosen = group.providers.find((item) => item.id === provider)
    return group.provider_key
      ? [...group.shared_fields, ...(chosen?.fields ?? [])]
      : group.fields.map((field) => field.key)
  }, [group, provider])

  const save = async (event: FormEvent) => {
    event.preventDefault()
    if (!group) return
    const values: Record<string, string> = {}
    for (const key of shownKeys) {
      const field = byKey.get(key)
      const draft = drafts[key]?.trim() ?? ''
      if (field && draft && (field.secret || draft !== (field.value ?? ''))) values[key] = draft
    }
    if (group.provider_key && provider && provider !== group.active_provider) values[group.provider_key] = provider
    if (!Object.keys(values).length) {
      toast.error(tr('Chưa có thay đổi để lưu. Các khóa để trống sẽ được giữ nguyên.', 'No changes to save. Blank key fields keep their existing values.'))
      return
    }
    setSaving(true)
    try {
      setGroups(await integrationsApi.update(group.service, values))
      setResults(({ [group.service]: _stale, ...rest }) => rest)   // a test result describes the old configuration
      toast.success(tr(`Đã lưu cấu hình ${title(group)}.`, `${title(group)} settings saved.`))
      setOpenService(null)
    } catch (err) {
      toast.error(errorMessage(err, tr('Không lưu được cấu hình. Kiểm tra khóa mã hóa và giá trị.', 'Could not save. Check the encryption key and field values.')))
    } finally {
      setSaving(false)
    }
  }

  const removeOverride = async (field: IntegrationField) => {
    if (!group || !window.confirm(`Xóa cấu hình admin của "${field.label}"? Giá trị sẽ quay về biến môi trường nếu có.`)) return
    setSaving(true)
    try {
      const rows = await integrationsApi.update(group.service, {}, [field.key])
      setGroups(rows)
      setResults(({ [group.service]: _stale, ...rest }) => rest)
      const refreshed = rows.find((item) => item.service === group.service)?.fields.find((item) => item.key === field.key)
      setDrafts((current) => ({ ...current, [field.key]: field.secret ? '' : refreshed?.value ?? '' }))
      toast.success('Đã xóa cấu hình admin.')
    } catch (err) {
      toast.error(errorMessage(err, 'Không xóa được cấu hình.'))
    } finally {
      setSaving(false)
    }
  }

  const test = async (item: IntegrationGroup) => {
    setTesting(item.service)
    setResults((current) => ({ ...current, [item.service]: { ok: false, message: tr('Đang kiểm tra kết nối…', 'Testing connection…') } }))
    try {
      const result = await integrationsApi.test(item.service)
      const message = en && item.service === 'ai' ? (result.ok ? 'Model connected.' : 'Model check failed.') : result.message_vi
      const detail = en && item.active_provider === 'qwen'
        ? (result.ok ? 'Qwen3-1.7B returned valid JSON.' : 'Check scripts/start-qwen.ps1 on the API host and retry.')
        : result.detail_vi
      setResults((current) => ({ ...current, [item.service]: { ok: result.ok, message, detail } }))
      if (result.ok) toast.success(message)
      else toast.error(message)
    } catch {
      setResults((current) => ({ ...current, [item.service]: { ok: false, message: tr('Không thể kết nối tới dịch vụ.', 'Could not reach the service.'), detail: tr('Kiểm tra máy chủ API đang chạy.', 'Check that the API server is running.') } }))
      toast.error(tr('Kiểm tra kết nối thất bại.', 'Connection test failed.'))
    } finally {
      setTesting(null)
    }
  }

  const active = (groups ?? []).filter((item) => item.status === 'active' && !item.simulated).length

  return (
    <>
      <PageHeader title={tr('Tích hợp & API keys', 'Integrations & API keys')} description={tr('Chọn dịch vụ, quản lý khóa và kiểm tra kết nối.', 'Choose providers, manage keys and test connections.')} />
      <div className="mb-5 space-y-3">
        {loadError && <Alert tone="amber">Không tải được cấu hình tích hợp: {loadError}</Alert>}
        <Alert tone="brand">
          {tr('Máy chủ mã hóa khóa bí mật và chỉ gửi trạng thái về trình duyệt. Cấu hình quản trị được ưu tiên hơn biến môi trường.',
            'Secrets are encrypted on the server. The browser only receives their status. Admin settings override environment defaults.')}
        </Alert>
      </div>

      {!groups ? <Spinner /> : groups.length === 0 ? (
        <Card><EmptyState icon={Plug} title="Chưa có dịch vụ tích hợp nào" /></Card>
      ) : (
        <>
          <p className="mb-3 text-sm text-slate-500"><strong className="text-slate-900">{active}</strong>/{groups.length} {tr('dịch vụ đã cấu hình', 'services configured')}</p>
          <div className="grid gap-4 lg:grid-cols-2">
            {groups.map((item) => {
              const Icon = ICONS[item.service] ?? Plug
              const speech = item.service === 'voice'
              const local = item.active_provider === 'qwen' || speech
              const status = speech
                ? { label: item.status === 'active' ? tr('Đã cài đặt', 'Installed') : tr('Chưa cài đặt', 'Not installed'), tone: STATUS[item.status].tone }
                : item.service === 'ai'
                ? { label: item.status === 'active' ? tr('Đã cấu hình', 'Configured') : tr('Thiếu cấu hình', 'Setup required'), tone: STATUS[item.status].tone }
                : item.simulated && item.status === 'active' ? { label: 'Chế độ mô phỏng', tone: 'amber' as const } : STATUS[item.status]
              const providerLabel = item.providers.find((p) => p.id === item.active_provider)?.label
              const result = results[item.service]
              const relevant = item.fields.filter((field) => (item.relevant_fields ?? item.fields.map((f) => f.key)).includes(field.key))
              const set = relevant.filter((field) => field.configured).length
              return (
                <Card key={item.service}>
                  <div className="flex items-start gap-4 p-5">
                    <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-700"><Icon className="h-5 w-5" /></span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-base font-semibold text-slate-900">{title(item)}</h3>
                        <Badge tone={status.tone} dot>{status.label}</Badge>
                      </div>
                      <p className="mt-0.5 text-sm text-slate-500">{description(item)}</p>
                      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                        {providerLabel && <><dt className="text-slate-500">{speech ? tr('Mô hình', 'Model') : tr('Nhà cung cấp', 'Provider')}</dt><dd className="break-words font-medium text-slate-900">{providerLabel}</dd></>}
                        {local ? <>
                          <dt className="text-slate-500">{tr('Xử lý', 'Inference')}</dt><dd>{tr('Cục bộ trên máy API', 'Local on API host')}</dd>
                        </> : <>
                          <dt className="text-slate-500">{tr('Đã cấu hình', 'Fields set')}</dt><dd className="text-slate-900">{set}/{relevant.length}</dd>
                        </>}
                        <dt className="text-slate-500">{tr('Cập nhật', 'Updated')}</dt><dd className="text-slate-900">{item.updated_at ? formatDate(item.updated_at) : tr('Dùng biến môi trường', 'Environment default')}</dd>
                      </dl>
                      {item.status !== 'active' && item.missing.length > 0 && (
                        <p className="mt-2 text-sm text-amber-700">Còn thiếu: {item.missing.map((key) => item.fields.find((field) => field.key === key)?.label ?? key).join(', ')}</p>
                      )}
                    </div>
                  </div>
                  {result && (
                    <div role="status" className={`mx-5 mb-4 rounded-lg border p-3 text-sm ${result.ok ? 'border-emerald-200 bg-emerald-50 text-emerald-900' : 'border-amber-200 bg-amber-50 text-amber-900'}`}>
                      <div className="flex items-center gap-2 font-semibold">{result.ok ? <CheckCircle2 className="h-4 w-4" /> : <AlertCircle className="h-4 w-4" />}{result.message}</div>
                      {result.detail && <p className="mt-1 opacity-90">{result.detail}</p>}
                    </div>
                  )}
                  <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 px-5 py-3">
                    {item.testable && (
                      <Button type="button" variant="secondary" size="sm" icon={Activity} loading={testing === item.service} disabled={!!testing || item.status === 'inactive'} onClick={() => void test(item)}>
                        {tr('Kiểm tra kết nối', 'Test connection')}
                      </Button>
                    )}
                    <Button type="button" size="sm" icon={Settings2} disabled={testing === item.service} onClick={() => open(item)}>{item.status === 'inactive' ? tr('Thiết lập', 'Set up') : tr('Cấu hình', 'Configure')}</Button>
                  </div>
                </Card>
              )
            })}
          </div>
        </>
      )}

      <Drawer
        open={!!group}
        onClose={() => !saving && setOpenService(null)}
        title={group?.service === 'voice' ? title(group) : group ? tr(`Cấu hình ${title(group)}`, `Configure ${title(group)}`) : ''}
        subtitle={group ? description(group) : undefined}
        footer={group && (
          <>
            <Button type="button" variant="secondary" disabled={saving} onClick={() => setOpenService(null)}>{tr('Hủy', 'Cancel')}</Button>
            <Button type="submit" form="integration-form" icon={Save} loading={saving}>{tr('Lưu cấu hình', 'Save settings')}</Button>
          </>
        )}
      >
        {group && (
          <form id="integration-form" onSubmit={(event) => void save(event)} className="space-y-5">
            <input type="text" name="username" autoComplete="username" className="hidden" aria-hidden="true" tabIndex={-1} readOnly />
            {group.service === 'voice' ? (
              <fieldset disabled={saving} className="space-y-3">
                <legend className="mb-2 font-semibold">{tr('Nhận dạng tiếng Việt', 'Vietnamese speech recognition')}</legend>
                {group.providers.map(({ id, label }) => (
                  <label key={id} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 focus-within:ring-2 focus-within:ring-brand-500 ${provider === id ? 'border-brand-600 bg-brand-50' : 'border-slate-200'}`}>
                    <input type="radio" name="voice-mode" className="mt-1 shrink-0 accent-brand-700" value={id} checked={provider === id} onChange={() => setProvider(id)} />
                    <span className="min-w-0 text-sm">
                      <strong className="block">{id === 'fast' ? tr('Nhanh', 'Fast') : tr('Chính xác', 'Accurate')} · {label}</strong>
                      {id === 'fast'
                        ? tr('Phản hồi nhanh hơn khi dùng CPU. Phù hợp với lệnh ngắn.', 'Faster on CPU. Suitable for short commands.')
                        : tr('Ưu tiên độ chính xác cho câu dài. Có thể cần thêm vài giây xử lý.', 'Prioritizes accuracy for longer sentences. May take a few extra seconds.')}
                    </span>
                  </label>
                ))}
                <p className="text-sm text-slate-600">{tr('Áp dụng cho mọi người từ lượt thu tiếp theo sau khi lưu. Tiếng Anh vẫn dùng Whisper Base. Mô hình trả lời Chat giữ nguyên.', 'Applies to everyone from the next recording after saving. English keeps using Whisper Base. The chat model stays the same.')}</p>
                {group.status === 'inactive' && <Alert tone="brand">
                  {tr('Trong apps/api, chạy', 'In apps/api, run')} <code className="break-all">python -m pip install -r requirements-voice.txt</code> {tr('rồi', 'then')} <code className="break-all">python -m scripts.setup_voice</code>.
                </Alert>}
              </fieldset>
            ) : group.service === 'ai' ? (
              <fieldset disabled={saving} className="space-y-2">
                <legend className="mb-2 font-semibold">{tr('Mô hình xử lý tin nhắn', 'Chat model')}</legend>
                {group.providers.map((item) => (
                  <label key={item.id} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 focus-within:ring-2 focus-within:ring-brand-500 ${provider === item.id ? 'border-brand-600 bg-brand-50' : 'border-slate-200'}`}>
                    <input className="mt-1 shrink-0 accent-brand-700" type="radio" value={item.id} name="provider" checked={provider === item.id} onChange={() => setProvider(item.id)} />
                    <span className="min-w-0 text-sm">
                      <strong className="block">{en && item.id === 'openai' ? 'OpenAI compatible' : item.label}</strong>
                      {item.id === 'qwen'
                        ? tr('Chạy trên máy API bằng llama.cpp, chỉ nhận văn bản. Không tự chuyển sang dịch vụ đám mây.', 'Text only, running on the API host via llama.cpp. No cloud fallback.')
                        : tr('Gửi yêu cầu đến dịch vụ đã cấu hình bằng khóa API.', 'Send prompts to the configured service using its API key.')}
                    </span>
                  </label>
                ))}
                <p className="text-sm text-slate-600">{tr('Áp dụng từ tin nhắn tiếp theo sau khi lưu. Khóa của các dịch vụ khác được giữ nguyên.', 'Changes apply to new messages after saving. Other provider keys are preserved.')}</p>
                {provider === 'qwen' && <Alert tone="brand">
                  {tr('Chạy', 'Run')} <code className="break-all">scripts/start-qwen.ps1</code> {tr('trên máy chạy API. Sau khi lưu, chọn “Kiểm tra kết nối”.', 'on the API host. After saving, select “Test connection”.')}
                </Alert>}
              </fieldset>
            ) : group.provider_key && (
              <Field label="Nhà cung cấp đang dùng" hint="Chỉ các khóa của nhà cung cấp được chọn mới hiển thị bên dưới.">
                <Select value={provider} onChange={(e) => setProvider(e.target.value)}>
                  {group.providers.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
                </Select>
              </Field>
            )}
            {shownKeys.length === 0 && group.service !== 'ai' && group.service !== 'voice' && <p className="text-sm text-slate-500">Nhà cung cấp này không cần khóa nào.</p>}
            {shownKeys.map((key) => {
              const field = byKey.get(key)
              if (!field) return null
              const required = (group.providers.find((item) => item.id === provider)?.required ?? group.required).includes(key)
              const choices = choicesFor(key)
              const hint = en && group.service === 'ai' ? undefined : HINTS[key]
              const inputType = field.secret ? 'password' : /_(url|uri)$/.test(key) ? 'url' : 'text'
              return (
                <div key={key} className="flex items-start gap-2">
                  <Field label={field.label} required={required} hint={hint} className="min-w-0 flex-1">
                    {choices ? (
                      <Select value={drafts[key] || choices[0][0]} onChange={(e) => setDrafts({ ...drafts, [key]: e.target.value })}>
                        {choices.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                      </Select>
                    ) : (
                      <Input
                        type={inputType}
                        autoComplete={field.secret ? 'new-password' : 'off'}
                        value={drafts[key] ?? ''}
                        placeholder={field.secret && field.configured ? tr('Đã có khóa, để trống để giữ nguyên', 'Leave blank to keep the saved key') : field.secret ? tr('Nhập khóa', 'Enter key') : tr('Chưa cấu hình', 'Not configured')}
                        onChange={(e) => setDrafts({ ...drafts, [key]: e.target.value })}
                      />
                    )}
                    <span className="mt-1 block">
                      <Badge tone={field.source === 'admin' ? 'brand' : field.source === 'environment' ? 'green' : 'gray'}>
                        {field.source === 'admin' ? tr('Cấu hình admin', 'Admin override') : field.source === 'environment' ? tr('Biến môi trường', 'Environment') : tr('Chưa cấu hình', 'Not configured')}
                      </Badge>
                    </span>
                  </Field>
                  {field.source === 'admin' && (
                    <IconButton type="button" icon={Trash2} label={`Xóa cấu hình ${field.label}`} disabled={saving} onClick={() => void removeOverride(field)} className="mt-6" />
                  )}
                </div>
              )
            })}
          </form>
        )}
      </Drawer>
    </>
  )
}
