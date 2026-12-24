import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, CheckCircle2, Clock, FileText, Percent, Wallet } from 'lucide-react'
import { useAuth } from '../../auth/AuthContext'
import { Composer } from '../../components/agent'
import { Alert, Button, Card, CardHeader, EmptyState, PageHeader, Spinner, StatCard, StatusBadge } from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { timeAgo } from '../../lib/format'
import { quoteApi, type FollowupQuote, type QuoteSummary } from '../../lib/operatorApi'
import { useOperator } from './OperatorLayout'
import { DESTINATION_LABEL, FOLLOWUP_LABEL, QUOTE_EXAMPLE, vnd } from './quoteFormat'

type Intake = Awaited<ReturnType<typeof quoteApi.intakeInbox>>

export function OperatorOverviewPage() {
  const { org } = useOperator()
  const { can } = useAuth()
  return (
    <>
      <PageHeader title={org.name} description={can('operator:quote') ? 'Dán tin nhắn của khách, trợ lý soạn nháp báo giá để bạn duyệt.' : undefined} />
      {can('operator:quote') && <QuoteDesk />}
      <h2 className="mb-3 mt-8 text-lg font-bold">Quy định đang áp dụng</h2>
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard label="Biên lợi nhuận tối thiểu" value={`${org.margin_floor_pct}%`} icon={Percent} tone="green" />
        <StatCard label="Khách đặt cọc" value={`${org.deposit_pct}%`} icon={Wallet} tone="amber" />
        <StatCard label="Báo giá có hiệu lực" value={`${org.quote_validity_days} ngày`} icon={Clock} tone="violet" />
      </div>
    </>
  )
}

function QuoteDesk() {
  const navigate = useNavigate()
  const [message, setMessage] = useState('')
  const [quotes, setQuotes] = useState<QuoteSummary[] | null>(null)
  const [followups, setFollowups] = useState<FollowupQuote[]>([])
  const [intake, setIntake] = useState<Intake>([])
  const [error, setError] = useState('')
  const write = (text: string) => navigate('/operator/quotes/new', { state: { message: text } })

  useEffect(() => {
    Promise.all([quoteApi.list(), quoteApi.followups(), quoteApi.intakeInbox()])
      .then(([all, due, inbox]) => { setQuotes(all); setFollowups(due); setIntake(inbox) })
      .catch((err) => { setError(errorMessage(err)); setQuotes([]) })
  }, [])
  const waiting = intake.length + followups.length

  return (
    <>
      <Composer label="Tin nhắn của khách" value={message} onChange={setMessage} onSubmit={() => write(message)} minLength={3} submit="Soạn báo giá"
        placeholder="Dán nguyên văn tin nhắn từ Zalo, Telegram hoặc email">
        {!message && <button type="button" className="pick" onClick={() => setMessage(QUOTE_EXAMPLE)}>Dùng tin nhắn mẫu</button>}
      </Composer>
      {error && <div className="mt-5"><Alert tone="red">{error}</Alert></div>}
      {quotes === null ? <Spinner /> : !error && (
        <div className="mt-5 grid items-start gap-5 xl:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
          <Card>
            <CardHeader title={waiting ? `${waiting} việc cần bạn xử lý` : 'Việc cần bạn xử lý'} />
            {!waiting ? <EmptyState icon={CheckCircle2} title="Không còn việc nào chờ" description="Tin nhắn trợ lý chưa trả lời được và báo giá cần nhắc khách sẽ hiện ở đây." /> : (
              <ul className="grid gap-2 px-3 pb-3">
                {intake.map((item) => (
                  <li key={item.id} data-hue="orange" className="tint flex flex-wrap items-center gap-3 rounded-lg p-3.5">
                    <div className="min-w-0 flex-[1_1_260px] text-sm text-ink">
                      <p className="font-semibold">{item.contact || 'Khách'} nhắn qua {item.channel === 'zalo' ? 'Zalo' : 'Telegram'}, {timeAgo(item.created_at)}</p>
                      <p className="mt-0.5">{item.text}</p>
                    </div>
                    <Button size="sm" onClick={() => write(item.text)}>Soạn báo giá</Button>
                  </li>
                ))}
                {followups.map((quote) => (
                  <li key={quote.id} data-hue="gold" className="tint flex flex-wrap items-center gap-3 rounded-lg p-3.5">
                    <div className="min-w-0 flex-[1_1_260px] text-sm text-ink">
                      <p className="font-semibold">{quote.code}, {quote.customer_name || 'khách chưa rõ tên'}</p>
                      <p className="mt-0.5">{FOLLOWUP_LABEL[quote.followup_reason]}</p>
                    </div>
                    <Link to={`/operator/quotes/${quote.id}`}><Button size="sm" variant="secondary">Mở báo giá</Button></Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card>
            <CardHeader title="Báo giá mới nhất" actions={<Link to="/operator/quotes" className="inline-flex min-h-9 items-center gap-1 text-sm font-semibold text-accent">Xem tất cả <ArrowRight className="h-4 w-4" /></Link>} />
            {quotes.length === 0 ? <EmptyState icon={FileText} title="Chưa có báo giá nào" /> : (
              <ul className="divide-y divide-slate-100 pb-2">
                {quotes.slice(0, 5).map((quote) => (
                  <li key={quote.id}>
                    <Link to={`/operator/quotes/${quote.id}`} className="flex items-center justify-between gap-3 px-5 py-3 text-sm hover:bg-slate-50">
                      <span className="min-w-0">
                        <span className="block truncate font-semibold">{quote.customer_name || quote.code}</span>
                        <span className="block truncate text-slate-500">{quote.pax} khách, {quote.destinations.map((d) => DESTINATION_LABEL[d] ?? d).join(', ')}</span>
                      </span>
                      <span className="shrink-0 text-right"><b className="block">{quote.price_vnd ? vnd(quote.price_vnd) : 'Chưa có giá'}</b><StatusBadge status={quote.status} /></span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </>
  )
}
