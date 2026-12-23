import { usePrefs } from '../atlas/Prefs'
import { useState } from 'react'
import { examplesFor } from '../data/extra'
import { DemoLabel, PageHeader, Callout, Src } from '../components/ui'

export default function Concierge() {
  const { vi } = usePrefs()
  const { CHAT_EXAMPLES } = examplesFor(vi)

  const [id, setId] = useState(CHAT_EXAMPLES[0].id)
  const ex = CHAT_EXAMPLES.find((e) => e.id === id)!
  return (
    <section className="page">
      <PageHeader
        eyebrow="AI Concierge"
        title="From a sentence to constraints"
        lead="The concierge turns free text into a structured constraint object that feeds the planner. It does not choose places; that is the planner’s job."
      />
      <DemoLabel>{vi ? 'không gọi mô hình ngôn ngữ' : 'no LLM is called'}</DemoLabel>
      <div className="chat-demo">
        <div className="chat">
          <div className="chips" role="group" aria-label={vi ? 'Câu hỏi mẫu' : 'Example prompts'}>
            {CHAT_EXAMPLES.map((e) => (
              <button
                key={e.id}
                type="button"
                className={e.id === id ? 'chip on' : 'chip'}
                aria-pressed={e.id === id}
                onClick={() => setId(e.id)}
              >
                {e.label}
              </button>
            ))}
          </div>
          <div className="bubble user">
            <span className="mono dim">{vi ? 'Du khách' : 'User'}</span>
            {ex.prompt}
          </div>
          <div className="bubble bot">
            <span className="mono dim">{vi ? 'Trợ lý (phản hồi mẫu)' : 'Concierge (sample reply)'}</span>
            {ex.reply}
          </div>
        </div>
        <aside className="inspector" aria-live="polite">
          <h3>{vi ? 'Ràng buộc đã nhận diện' : 'Extracted constraints'}</h3>
          <dl>
            {ex.constraints.map(([k, v], i) => (
              <div key={i} className={k === (vi ? 'Còn thiếu' : 'Missing') ? 'row missing' : 'row'}>
                <dt className="mono">{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        </aside>
      </div>

      <h2>{vi ? 'Cách hệ thống xử lý hội thoại' : 'What the repository really does'}</h2>
      <ul className="plain">
        {vi ? (
          <>
            <li>
              <code>POST /api/chat/message</code> dùng <code>CONVERSATION_PARSER</code> để phân tích câu hỏi.
              Pydantic kiểm tra kết quả tại <Src path="apps/api/app/api/routes/chat.py" />.
            </li>
            <li>
              <code>POST /api/trips/stream</code> gửi sự kiện SSE khi hệ thống ghép điểm dừng và tìm tuyến, giúp du
              khách theo dõi tiến độ.
            </li>
            <li>
              Khi thiếu khóa mô hình và <code>LLM_FALLBACK_ENABLED=true</code>, bộ quy tắc cục bộ trả về{' '}
              <code>status: "fallback"</code> và <code>assistant_mode: "local_fallback"</code>. Xem chế độ đang
              dùng qua <code>GET /api/chat/status</code>.
            </li>
            <li>
              Tính năng trò chuyện yêu cầu đăng nhập với vai trò du khách. Tài khoản sai vai trò nhận{' '}
              <code>ROLE_FORBIDDEN</code>.
            </li>
            <li>
              20 quy trình dùng bộ câu lệnh phiên bản <code>3.2.0</code> tại{' '}
              <Src path="apps/api/app/prompts/v3_2_0/" />.
            </li>
          </>
        ) : (
          <>
            <li>
              <code>POST /api/chat/message</code> runs the <code>CONVERSATION_PARSER</code> prompt and validates
              the result against a strict Pydantic schema (<Src path="apps/api/app/api/routes/chat.py" />
              ).
            </li>
            <li>
              <strong>Streaming Trip Generation:</strong> <code>POST /api/trips/stream</code> generates itineraries
              progressively over Server-Sent Events (SSE), delivering real-time status updates as stops and routes
              resolve.
            </li>
            <li>
              With no LLM key configured and <code>LLM_FALLBACK_ENABLED=true</code>, a deterministic local
              heuristic answers instead; the response says <code>status: "fallback"</code> and{' '}
              <code>assistant_mode: "local_fallback"</code>. <code>GET /api/chat/status</code> reports which mode
              is active.
            </li>
            <li>
              Chat is an authenticated traveler feature: non-travelers receive <code>ROLE_FORBIDDEN</code>.
            </li>
            <li>
              Prompts are versioned (<code>3.2.0</code>) across 20 specialized workflows under{' '}
              <Src path="apps/api/app/prompts/v3_2_0/" />.
            </li>
          </>
        )}
      </ul>
      <Callout title={vi ? 'Về ví dụ trên' : 'About the demo above'}>
        {vi ? (
          <>
            Câu hỏi, phản hồi và ràng buộc là ví dụ soạn sẵn. Kết quả thực tế phụ thuộc vào cấu hình mô hình và câu
            lệnh.
          </>
        ) : (
          <>
            The prompts, replies and constraints are hand-written samples to illustrate the shape of the output.
            Real extraction depends on the configured model and prompt.
          </>
        )}
      </Callout>
    </section>
  )
}
