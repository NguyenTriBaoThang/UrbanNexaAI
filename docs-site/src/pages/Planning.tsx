import { usePrefs } from '../atlas/Prefs'
import { useState } from 'react'
import { RotateCcw, Zap, Lock, ShieldCheck, History, Check } from 'lucide-react'
import { examplesFor } from '../data/extra'
import { DemoLabel, PageHeader, Callout, Src } from '../components/ui'

function Pipeline() {
  const { vi } = usePrefs()
  const { PIPELINE } = examplesFor(vi)

  const [id, setId] = useState(PIPELINE[0].id)
  const step = PIPELINE.find((p) => p.id === id)!
  return (
    <div className="pipe">
      <ol className="pipe-steps">
        {PIPELINE.map((p, i) => (
          <li key={p.id}>
            <button
              type="button"
              className={p.id === id ? 'on' : ''}
              aria-pressed={p.id === id}
              onClick={() => setId(p.id)}
              style={{ ['--i' as string]: i }}
            >
              <span className="mono">{String(i + 1).padStart(2, '0')}</span>
              {p.title}
            </button>
          </li>
        ))}
      </ol>
      <aside className="detail" aria-live="polite">
        <h3>{step.title}</h3>
        <p>{step.text}</p>
        <p>
          <span className="mono dim">{vi ? 'Mã nguồn' : 'Where'} </span>
          <Src path={step.where} />
        </p>
      </aside>
    </div>
  )
}

function Replan() {
  const { vi } = usePrefs()
  const { REPLAN_BEFORE, REPLAN_AFTER } = examplesFor(vi)

  const [cancelled, setCancelled] = useState(false)
  const rows = REPLAN_BEFORE.map((r) =>
    cancelled && r.time === REPLAN_AFTER.time ? { ...REPLAN_AFTER, swapped: true } : { ...r, swapped: false },
  )
  return (
    <div className="replan">
      <ul className="timeline">
        {rows.map((r) => (
          <li key={r.time} className={r.swapped ? 'swapped' : ''}>
            <span className="mono time">{r.time}</span>
            <div>
              <strong>{r.name}</strong>
              <small>
                {r.kind} · {r.slot}
              </small>
            </div>
          </li>
        ))}
      </ul>
      <div className="replan-side">
        {!cancelled ? (
          <button type="button" className="btn primary" onClick={() => setCancelled(true)}>
            <Zap size={16} aria-hidden /> {vi ? 'Mô phỏng hủy ca' : 'Simulate Slot Cancellation'}
          </button>
        ) : (
          <>
            <p className="notice" role="status">
              {vi ? 'Ca ban đầu không còn chỗ.' : 'Original experience became unavailable.'}
              <br />
              {vi ? 'Bộ lập lịch đã tìm phương án thay thế.' : 'The planner searched for a feasible alternative.'}
            </p>
            <button type="button" className="btn" onClick={() => setCancelled(false)}>
              <RotateCcw size={16} aria-hidden /> {vi ? 'Đặt lại' : 'Reset'}
            </button>
          </>
        )}
      </div>
    </div>
  )
}

export default function Planning() {
  const { vi } = usePrefs()

  return (
    <section className="page">
      <PageHeader
        eyebrow="Planning"
        title="From intent to a feasible itinerary"
        lead="Each step narrows the candidate space. Deterministic rules strictly enforce physical feasibility (time, opening hours, capacity, budget, return deadlines); machine learning and LLMs only advise or break ties."
      />

      <h2>{vi ? 'Các bước lập lịch' : 'Planning pipeline'}</h2>
      <Pipeline />
      <Callout title={vi ? 'Kiểm tra dữ liệu trước khi xếp lịch' : 'Guaranteed Non-Hallucination'}>
        {vi ? (
          <>
            Hai bước đầu chuyển nhu cầu thành tham số Pydantic. Bước 3 tìm bản ghi bằng từ khóa hoặc vectơ E5. Từ
            bước 4 đến 7, bộ lập lịch áp dụng quy tắc để chọn ca. Xem{' '}
            <Src path="apps/api/app/services/planner_service.py" /> và{' '}
            <Src path="apps/api/app/services/planner_engine.py" />.
          </>
        ) : (
          <>
            Steps 1–2 parse user intent into typed Pydantic parameters; step 3 retrieves database records via
            keyword or E5 vector similarity; steps 4–7 execute pure deterministic scheduling. No probabilistic
            model or LLM is ever called while an itinerary is built. Sources:{' '}
            <Src path="apps/api/app/services/planner_service.py" /> and{' '}
            <Src path="apps/api/app/services/planner_engine.py" />.
          </>
        )}
      </Callout>

      <h2>{vi ? 'Điều kiện để lịch trình khả thi' : 'Mathematical feasibility constraints'}</h2>
      <p className="lead">
        {vi
          ? 'Bộ lập lịch chọn lần lượt từng điểm dừng và kiểm tra sáu điều kiện bắt buộc.'
          : 'The deterministic scheduling engine treats travel planning as a constrained sequential selection problem with 6 hard invariant checks:'}
      </p>
      <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))' }}>
        <article className="card">
          <h3 style={{ display: 'flex', alignItems: 'center', gap: 6, color: 'var(--cyan)' }}>
            <Check size={16} /> {vi ? '1. Đến đúng giờ' : '1. Temporal Feasibility'}
          </h3>
          <p className="small">
            {vi ? (
              <>
                Khách phải đến điểm <code>i</code> trước hoặc đúng lúc ca <code>s</code> bắt đầu, sau khi rời điểm{' '}
                <code>i-1</code>.
              </>
            ) : (
              <>
                Each scheduled slot <code>s</code> at stop <code>i</code> must start after the arrival time from
                stop <code>i-1</code>:
              </>
            )}
          </p>
          <code className="mono small">arrival(i) = depart(i-1) + ETA(i-1, i) ≤ start_at(s)</code>
        </article>
        <article className="card">
          <h3 style={{ display: 'flex', alignItems: 'center', gap: 6, color: 'var(--cyan)' }}>
            <Check size={16} /> {vi ? '2. Về kịp hạn' : '2. Return Deadline Feasibility'}
          </h3>
          <p className="small">
            {vi
              ? 'Sau điểm cuối, khách phải còn đủ thời gian về nơi xuất phát trước hạn.'
              : "The final itinerary stop must allow sufficient return travel time before the user's hard deadline:"}
          </p>
          <code className="mono small">end_at(s_last) + ETA(last, origin) ≤ return_deadline</code>
        </article>
        <article className="card">
          <h3 style={{ display: 'flex', alignItems: 'center', gap: 6, color: 'var(--green)' }}>
            <Check size={16} /> {vi ? '3. Ngân sách' : '3. Budget Envelope'}
          </h3>
          <p className="small">
            {vi
              ? 'Tổng chi phí các hoạt động và di chuyển của cả nhóm không được vượt ngân sách.'
              : 'Total accumulated cost across all stops must never exceed the specified maximum budget:'}
          </p>
          <code className="mono small">Σ (price_vnd × group_size) + Σ travel_cost ≤ budget_vnd</code>
        </article>
        <article className="card">
          <h3 style={{ display: 'flex', alignItems: 'center', gap: 6, color: 'var(--green)' }}>
            <Check size={16} /> {vi ? '4. Số chỗ còn lại' : '4. Real Capacity Feasibility'}
          </h3>
          <p className="small">
            {vi
              ? 'Ca cần đủ chỗ cho cả nhóm. Khi thiếu dữ liệu về sức chứa, điểm dừng được đánh dấu chờ xác nhận.'
              : 'Slots must have verified open seats. If capacity is unreported, the stop is flagged tentative:'}
          </p>
          <code className="mono small">available_reported ≥ group_size</code>
        </article>
        <article className="card">
          <h3 style={{ display: 'flex', alignItems: 'center', gap: 6, color: 'var(--amber)' }}>
            <Lock size={16} /> {vi ? '5. Giữ điểm đã khóa' : '5. Locked Stops Preservation'}
          </h3>
          <p className="small">
            {vi ? (
              <>
                Giữ nguyên giờ và thứ tự của các điểm khách đã khóa (<Src path="is_locked=True" />
                ). Chỉ điều chỉnh các điểm linh hoạt.
              </>
            ) : (
              <>
                Stops pinned by the traveler (<Src path="is_locked=True" />) remain strictly fixed in order and
                timing during replanning; only flexible stops are altered.
              </>
            )}
          </p>
        </article>
        <article className="card">
          <h3 style={{ display: 'flex', alignItems: 'center', gap: 6, color: 'var(--amber)' }}>
            <ShieldCheck size={16} /> {vi ? '6. Tuyến di chuyển' : '6. Road Route Accuracy'}
          </h3>
          <p className="small">
            {vi
              ? 'Thời gian và khoảng cách tính theo từng chặng đường. Goong cung cấp tuyến xe, Valhalla hỗ trợ đi bộ khi được cấu hình.'
              : 'The planner uses road geometry and travel times from Goong for vehicles and, when configured, Valhalla for walking.'}
          </p>
        </article>
      </div>

      <h2>{vi ? 'Điều chỉnh lịch khi có thay đổi' : 'Dynamic replanning & Event reaction'}</h2>
      <p className="lead">
        {vi
          ? 'Khi đối tác hủy ca hoặc thời tiết xấu ảnh hưởng đến một điểm ngoài trời, hệ thống tìm các phương án thay thế phù hợp trong cơ sở dữ liệu.'
          : 'When a provider cancels a slot or severe weather impacts an outdoor stop, the system dispatches an operational event and proposes valid alternatives from the database.'}
      </p>
      <DemoLabel>{vi ? 'không gọi máy chủ' : 'the production backend is not running'}</DemoLabel>
      <Replan />
      <ul className="plain">
        {vi ? (
          <>
            <li>
              Hai sự kiện được hỗ trợ là <code>SLOT_CANCELLED</code> và <code>WEATHER_ALERT</code> tại{' '}
              <Src path="apps/api/app/services/replanning_service.py" />.
            </li>
            <li>
              <code>POST /api/itineraries/{'{id}'}/replan-advice</code> lọc ứng viên khả thi.{' '}
              <code>REPLAN_ADVISOR</code> chọn phương án theo ngữ cảnh và <code>XAI_EXPLANATION</code> giải thích
              lý do.
            </li>
            <li>
              <code>POST …/replan-advice/accept</code> lưu lịch đã chấp nhận thành phiên bản mới.
            </li>
          </>
        ) : (
          <>
            <li>
              <strong>Supported Events:</strong> <code>SLOT_CANCELLED</code> and <code>WEATHER_ALERT</code> (
              <Src path="apps/api/app/services/replanning_service.py" />
              ).
            </li>
            <li>
              <strong>Proposal Selection:</strong> <code>POST /api/itineraries/{'{id}'}/replan-advice</code>{' '}
              queries feasible database alternatives; the <code>REPLAN_ADVISOR</code> prompt recommends the best
              contextual choice and <code>XAI_EXPLANATION</code> provides a human-readable justification.
            </li>
            <li>
              <strong>Immutable Version Commit:</strong> <code>POST …/replan-advice/accept</code> creates a new
              sequential version snapshot.
            </li>
          </>
        )}
      </ul>

      <h2>{vi ? 'Quản lý phiên bản và khôi phục lịch' : 'Itinerary versioning & Atomic rollback'}</h2>
      <p className="lead">
        {vi
          ? 'Mỗi lần chỉnh sửa tạo một bản lưu riêng, giúp tra cứu lịch sử thay đổi và khôi phục khi cần.'
          : 'Every modification generates an immutable version snapshot, preserving complete audit history and enabling instant rollback.'}
      </p>
      <div className="card" style={{ background: 'var(--panel2)' }}>
        <h3 style={{ display: 'flex', alignItems: 'center', gap: 8, color: 'var(--cyan)' }}>
          <History size={18} /> {vi ? 'API khôi phục' : 'Verified Rollback Endpoint:'}{' '}
          <code>
            POST /api/trips/{'{id}'}/restore/{'{version}'}
          </code>
        </h3>
        <p>
          {vi
            ? 'Khi khôi phục, API sao chép lịch cũ thành phiên bản mới, đối chiếu giá hiện hành và báo những ca phát sinh xung đột.'
            : 'When restoring an earlier version, the API copies the historical snapshot into a new active version, automatically re-verifies pricing against current rate cards, and reports any newly emerged slot conflicts.'}
        </p>
        <Src path="apps/api/app/api/routes/trips.py" />
      </div>
    </section>
  )
}
