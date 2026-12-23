import { usePrefs } from '../atlas/Prefs'
import { normalize } from '../data/search'
import { REPO_URL } from '../data/site'
import { useEffect, useMemo, useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { groupsFor, type Endpoint } from '../data/api'
import { CodeBlock } from '../components/CodeBlock'
import { PageHeader, Callout } from '../components/ui'

const ACCESS: Record<string, string> = {
  public: 'No auth dependency',
  optional: 'Optional session',
  session: 'Signed-in user',
  traveler: 'Traveler role',
  provider: 'Provider role',
  admin: 'Admin role',
}

const ACCESS_VI: Record<string, string> = {
  public: 'Công khai',
  optional: 'Đăng nhập tùy chọn',
  session: 'Đã đăng nhập',
  traveler: 'Du khách',
  provider: 'Đối tác',
  admin: 'Quản trị viên',
}

function Row({ e }: { e: Endpoint }) {
  const { vi } = usePrefs()
  const [open, setOpen] = useState(false)
  const expandable = Boolean(e.request || e.response || e.signature?.length)
  return (
    <li className="ep">
      <button
        type="button"
        className="ep-head"
        onClick={() => expandable && setOpen(!open)}
        aria-expanded={expandable ? open : undefined}
        disabled={!expandable}
      >
        <span className={`method m-${e.method}`}>{e.method}</span>
        <code className="path">{e.path}</code>
        {e.access && <span className="acc mono">{(vi ? ACCESS_VI : ACCESS)[e.access]}</span>}
        {expandable && <ChevronDown size={16} className={open ? 'rot' : ''} aria-hidden />}
      </button>
      <p className="ep-sum">
        {e.summary} <span className="mono dim">{e.source}</span>
      </p>
      {open && (
        <div className="ep-body">
          {e.signature && (
            <ul className="signature">
              {e.signature.map((item) => (
                <li key={item}>
                  <code>{item}</code>
                </li>
              ))}
            </ul>
          )}
          {e.request && <CodeBlock label={vi ? 'Yêu cầu' : 'Request'} code={e.request} />}
          {e.response && <CodeBlock label={vi ? 'Phản hồi' : 'Response'} code={e.response} />}
        </div>
      )}
    </li>
  )
}

const query = () => new URLSearchParams(location.hash.split('?')[1]).get('q') || ''

export default function ApiExplorer() {
  const { vi } = usePrefs()
  const API_GROUPS = groupsFor(vi)
  const [group, setGroup] = useState('all')
  const [q, setQ] = useState(query)
  useEffect(() => {
    const sync = () => {
      setGroup('all')
      setQ(query())
    }
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])
  const needle = normalize(q.trim())
  const groups = useMemo(
    () =>
      API_GROUPS.map((g) => ({
        ...g,
        endpoints: g.endpoints.filter(
          (e) =>
            (group === 'all' || group === g.id) &&
            normalize(`${e.method} ${e.path} ${e.summary} ${e.alternateSummary ?? ''}`).includes(needle),
        ),
      })).filter((g) => g.endpoints.length),
    [group, needle, API_GROUPS],
  )
  const total = API_GROUPS.reduce((n, g) => n + g.endpoints.length, 0)

  return (
    <section className="page">
      <PageHeader
        eyebrow="API"
        title="Endpoint reference"
        lead={`${total} endpoints extracted from the FastAPI routers. This is documentation only: nothing on this page calls a server.`}
      />
      <Callout title={vi ? 'Cách đọc tài liệu' : 'Source of truth'}>
        {vi ? (
          <>
            {total} cặp phương thức và đường dẫn được lấy từ{' '}
            <a href={REPO_URL + '/blob/main/docs/openapi.json'}>bản OpenAPI</a>. Mở một dòng để xem tham số, kiểu
            dữ liệu và mã phản hồi. Dấu hỏi cho biết tham số tùy chọn. Ví dụ đã rút gọn. Một số đường dẫn có nhãn
            quyền truy cập. Hãy kiểm tra quyền trong mã nguồn trước khi gọi API. Xem Swagger tại <code>/docs</code>{' '}
            và lược đồ tại <code>/openapi.json</code>. Lược đồ không liệt kê các đường dẫn nhận thông báo và kết
            quả thanh toán.
          </>
        ) : (
          <>
            All {total} method and path pairs come from the{' '}
            <a href={REPO_URL + '/blob/main/docs/openapi.json'}>OpenAPI snapshot</a>. Open a row for parameters,
            body type and response codes. A question mark marks an optional parameter. Examples are abbreviated.
            Access labels cover selected routes only. Always check the route dependencies. When the API is running,
            Swagger UI is at <code>/docs</code> and the schema is at <code>/openapi.json</code>. Payment IPN and
            return callbacks are excluded from the schema and omitted here.
          </>
        )}
      </Callout>
      <div className="filters">
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={vi ? 'Lọc API theo tên hoặc đường dẫn…' : 'Filter endpoints…'}
          aria-label={vi ? 'Lọc API' : 'Filter endpoints'}
        />
        <div className="chips" role="group" aria-label={vi ? 'Nhóm API' : 'Group'}>
          {[{ id: 'all', title: vi ? 'Tất cả' : 'All' }, ...API_GROUPS].map((g) => (
            <button
              key={g.id}
              type="button"
              className={group === g.id ? 'chip on' : 'chip'}
              aria-pressed={group === g.id}
              onClick={() => setGroup(g.id)}
            >
              {g.title}
            </button>
          ))}
        </div>
      </div>
      {groups.map((g) => (
        <div key={g.id}>
          <h2>{g.title}</h2>
          <ul className="eps">
            {g.endpoints.map((e) => (
              <Row key={e.method + e.path} e={e} />
            ))}
          </ul>
        </div>
      ))}
      {!groups.length && <p>{vi ? 'Không tìm thấy API phù hợp.' : 'No endpoints match.'}</p>}
    </section>
  )
}
