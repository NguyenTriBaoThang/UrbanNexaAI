import { useEffect, useState } from 'react'
import { Check, CircleAlert, LoaderCircle } from 'lucide-react'
import { useTranslation } from '../../i18n'
import type { Turn } from '../trip/assistant'

function Seconds() {
  const [count, setCount] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => setCount((n) => n + 1), 1000)
    return () => clearInterval(timer)
  }, [])
  return count > 2 ? <span className="step-time" aria-hidden="true">{count}s</span> : null
}

const time = (ms: number) => ms < 950 ? `${ms} ms` : `${(ms / 1000).toFixed(1)}s`

/** What the assistant is doing, line by line while it works and folded away once it has finished. */
export function StepList({ turn, live }: { turn: Turn; live: boolean }) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  if (!turn.steps.length) return live ? <ol className="steps"><li data-status="running"><LoaderCircle size={18} aria-hidden="true" /><div><b>{en ? 'Connecting' : 'Đang kết nối'}</b></div></li></ol> : null
  const list = (
    <ol className="steps">
      {turn.steps.map(({ id, status, label, detail, ms }) => {
        const Icon = status === 'running' ? LoaderCircle : status === 'done' ? Check : CircleAlert
        return (
          <li key={id} data-status={status}>
            <Icon size={18} aria-hidden="true" />
            <div><b>{label[locale]}</b>{detail && <p>{detail[locale]}</p>}</div>
            {status === 'running' ? <Seconds /> : ms != null && <span className="step-time">{time(ms)}</span>}
          </li>
        )
      })}
    </ol>
  )
  if (live) return list
  const total = turn.steps.reduce((sum, { ms = 0 }) => sum + ms, 0)
  const broken = turn.steps.some(({ status }) => status === 'failed')
  return (
    <details className="steps-done" open={broken || undefined}>
      <summary>{en ? `${turn.steps.length} ${turn.steps.length === 1 ? 'step' : 'steps'}` : `Đã làm ${turn.steps.length} bước`}{broken ? (en ? ', one did not finish' : ', có bước không xong') : en ? ` in ${time(total)}` : ` trong ${time(total)}`}</summary>
      {list}
      {turn.run && <p className="step-run">{en ? 'Reference' : 'Mã lượt'} <code>{turn.run.slice(0, 8)}</code></p>}
    </details>
  )
}
