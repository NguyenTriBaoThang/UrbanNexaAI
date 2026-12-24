import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Check, MessageSquareText } from 'lucide-react'
import { Composer, Proposal, Working } from '../../components/agent'
import { Alert, Button, EmptyState, Field, Input, PageHeader, Select } from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { quoteApi, type QuoteDraft, type QuoteRequest } from '../../lib/operatorApi'
import { DESTINATION_LABEL, FIELD_LABEL, QUOTE_EXAMPLE, SEGMENT_LABEL } from './quoteFormat'

const num = (v: string) => (v === '' ? null : Number(v))

export function OperatorQuoteNewPage() {
  const navigate = useNavigate()
  const sent = (useLocation().state as { message?: string } | null)?.message ?? ''   // written on the overview page
  const [message, setMessage] = useState(sent)
  const [draft, setDraft] = useState<QuoteDraft | null>(null)
  const [req, setReq] = useState<QuoteRequest | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  const parse = async () => {
    setBusy('parse')
    setError('')
    setDraft(null)
    setReq(null)
    try {
      const result = await quoteApi.draft({ message, parse_only: true })
      setDraft(result)
      setReq(result.request)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy('')
    }
  }

  const started = useRef(false)
  useEffect(() => {
    if (!sent || started.current) return
    started.current = true
    navigate('.', { replace: true, state: null })   // a reload must not send it again
    void parse()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const create = async () => {
    if (!req) return
    setBusy('create')
    setError('')
    try {
      const result = await quoteApi.draft({ message, request: req })
      if (result.quote) navigate(`/operator/quotes/${result.quote.id}`)
      else { setDraft(result); setReq(result.request) }  // still missing something: show the questions
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy('')
    }
  }

  const patch = (change: Partial<QuoteRequest>) => setReq((prev) => {
    if (!prev) return prev
    const next = { ...prev, ...change }
    const required: Array<[string, unknown]> = [['pax', next.pax], ['days', next.days], ['start_date', next.start_date], ['destinations', next.destinations.length]]
    return { ...next, missing_fields: required.filter(([, v]) => !v).map(([k]) => k) }
  })
  const missing = (field: string) => req?.missing_fields.includes(field) ?? false
  const toggleDest = (key: string) => req && patch({ destinations: req.destinations.includes(key) ? req.destinations.filter((d) => d !== key) : [...req.destinations, key] })

  return (
    <>
      <PageHeader title="Báo giá mới" description="Dán tin nhắn của khách. Trợ lý đọc ra yêu cầu, bạn kiểm tra rồi mới tạo nháp." />
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div className="space-y-4 xl:sticky xl:top-20">
          <Composer label="Tin nhắn của khách" value={message} onChange={setMessage} onSubmit={() => void parse()} busy={busy === 'parse'} disabled={busy === 'create'}
            minLength={3} rows={6} submit="Đọc yêu cầu" placeholder="Dán nguyên văn tin nhắn từ Zalo, Telegram hoặc email">
            {!message && <button type="button" className="pick" onClick={() => setMessage(QUOTE_EXAMPLE)}>Dùng tin nhắn mẫu</button>}
          </Composer>
          {error && <Alert tone="red">{error}</Alert>}
        </div>

        {busy === 'parse' ? <Working>Đang đọc tin nhắn của khách</Working> : !req || !draft ? (
          <div className="rounded-xl bg-white"><EmptyState icon={MessageSquareText} title="Yêu cầu của khách sẽ hiện ở đây" description="Số khách, số ngày, ngày đi, điểm đến và ngân sách được tách sẵn để bạn sửa." /></div>
        ) : (
          <Proposal title="Khách cần gì" description={draft.parser === 'llm' ? 'AI đọc từ tin nhắn. Sửa lại nếu chưa đúng.' : 'Đọc bằng quy tắc có sẵn, không dùng AI. Hãy kiểm tra kỹ từng ô.'}
            actions={<>
              <Button loading={busy === 'create'} disabled={req.missing_fields.length > 0} onClick={() => void create()}>Tạo nháp báo giá</Button>
              {req.missing_fields.length > 0 && <span className="text-sm text-slate-600">Còn thiếu: {req.missing_fields.map((f) => (FIELD_LABEL[f] ?? f).toLowerCase()).join(', ')}</span>}
            </>}>
            {req.missing_fields.length > 0 && (
              <Alert tone="amber" title="Nên hỏi thêm khách">
                <ul className="list-disc pl-5">{(draft.questions.length ? draft.questions : req.missing_fields.map((f) => FIELD_LABEL[f] ?? f)).map((q) => <li key={q}>{q}</li>)}</ul>
              </Alert>
            )}
            <fieldset>
              <legend className="mb-1.5 text-sm font-semibold text-slate-800">Điểm đến<span className="ml-0.5 text-rose-600">*</span></legend>
              <div className="flex flex-wrap gap-2">
                {Object.entries(DESTINATION_LABEL).map(([k, v]) => (
                  <button key={k} type="button" className="pick" onClick={() => toggleDest(k)} aria-pressed={req.destinations.includes(k)}>{req.destinations.includes(k) && <Check />}{v}</button>
                ))}
              </div>
              {missing('destinations') && <p className="mt-1 text-xs text-rose-600">Chọn ít nhất một điểm đến</p>}
            </fieldset>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Số khách" required error={missing('pax') ? 'Tin nhắn chưa nói số khách' : undefined}>
                <Input type="number" min={1} max={60} invalid={missing('pax')} value={req.pax ?? ''} onChange={(e) => patch({ pax: num(e.target.value) })} />
              </Field>
              <Field label="Số ngày" required error={missing('days') ? 'Tin nhắn chưa nói số ngày' : undefined}>
                <Input type="number" min={1} max={3} invalid={missing('days')} value={req.days ?? ''} onChange={(e) => patch({ days: num(e.target.value) })} />
              </Field>
              <Field label="Ngày khởi hành" required error={missing('start_date') ? 'Tin nhắn chưa nói ngày đi' : undefined}>
                <Input type="date" invalid={missing('start_date')} value={req.start_date ?? ''} onChange={(e) => patch({ start_date: e.target.value || null })} />
              </Field>
              <Field label="Nhóm khách" hint={req.assumed_fields.includes('segment') ? 'Khách chưa nói rõ, đang để tạm là gia đình' : undefined}>
                <Select value={req.segment ?? 'family'} onChange={(e) => patch({ segment: e.target.value as QuoteRequest['segment'] })}>
                  {Object.entries(SEGMENT_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </Select>
              </Field>
              <Field label="Ngân sách mỗi khách (đồng)">
                <Input type="number" min={0} value={req.budget_per_pax ?? ''} onChange={(e) => patch({ budget_per_pax: num(e.target.value) })} />
              </Field>
              <Field label="Tên khách hoặc công ty">
                <Input value={req.customer_name ?? ''} onChange={(e) => patch({ customer_name: e.target.value || null })} />
              </Field>
            </div>
          </Proposal>
        )}
      </div>
    </>
  )
}
