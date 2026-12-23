import { reportEntry } from './reportIndex'
import { useEffect, useState } from 'react'
import { ArrowUpRight } from 'lucide-react'
import { REPO_URL } from '../data/site'
import { usePrefs } from './Prefs'
import report from './report.json'

const plans = [
  {
    vi: 'Cân bằng',
    en: 'Balanced',
    cost: 350000,
    back: '11:58',
    photos: true,
    route: ['Triển lãm ảnh → Lớp gốm → Ăn chay', 'Photo exhibition → Pottery → Vegetarian lunch'],
  },
  {
    vi: 'Về sớm',
    en: 'Earlier return',
    cost: 316000,
    back: '11:43',
    photos: true,
    route: ['Triển lãm ảnh → Lớp gốm → Cơm gia đình', 'Photo exhibition → Pottery → Family lunch'],
  },
  {
    vi: 'Tiết kiệm',
    en: 'Budget',
    cost: 256000,
    back: '11:43',
    photos: false,
    route: ['Dạo vườn → Lớp gốm → Cơm gia đình', 'Garden → Pottery → Family lunch'],
  },
]

function CaseStudy() {
  const { vi } = usePrefs()
  const [budget, setBudget] = useState(500000)
  const [photos, requirePhotos] = useState(false)
  const [choice, choose] = useState(0)
  const eligible = plans.map((p) => p.cost <= budget && (!photos || p.photos))
  const selected = eligible[choice] ? choice : eligible.indexOf(true)
  const current = plans[selected]
  const money = (v: number) => v.toLocaleString(vi ? 'vi-VN' : 'en-US') + ' ₫'
  return (
    <div className="case">
      <blockquote>
        {vi
          ? report[0].sections.find((s) => s.title.startsWith('2.2.7.'))?.body[1]
          : '“Two of us will walk from Bến Thành Market at 9 AM. We have 500,000 VND together and must return before noon. We want a 10 AM pottery class, lunch and old photos of Saigon. Prefer indoor places if it rains.”'}
      </blockquote>
      <label>
        {vi ? 'Ngân sách cho hai người' : 'Budget for two'} · <strong>{money(budget)}</strong>
        <input
          type="range"
          min="200000"
          max="500000"
          step="1000"
          value={budget}
          aria-valuetext={money(budget)}
          onChange={(e) => setBudget(Number(e.target.value))}
        />
      </label>
      <label className="photo-filter">
        <input type="checkbox" checked={photos} onChange={(e) => requirePhotos(e.target.checked)} />
        {vi ? 'Bắt buộc xem triển lãm ảnh' : 'Require a photo exhibition'}
      </label>
      <div className="opts">
        {plans.map((p, i) => (
          <button key={p.en} disabled={!eligible[i]} onClick={() => choose(i)} aria-pressed={selected === i}>
            {vi ? p.vi : p.en} · {money(p.cost)} · {p.back}
            <span>{p.route[vi ? 0 : 1]}</span>
            {!eligible[i] && (
              <small>
                {p.cost > budget
                  ? vi
                    ? 'Vượt ngân sách'
                    : 'Over budget'
                  : vi
                    ? 'Thiếu triển lãm ảnh'
                    : 'No exhibition'}
              </small>
            )}
          </button>
        ))}
      </div>
      <output aria-live="polite">
        {current
          ? vi
            ? 'Cả nhóm còn ' + money(budget - current.cost) + ' · Về chợ lúc ' + current.back
            : money(budget - current.cost) + ' left for the group · Back at ' + current.back
          : vi
            ? 'Không có phương án mẫu nào thỏa cả hai điều kiện.'
            : 'No sample matches both constraints.'}
      </output>
      <p>
        {vi
          ? 'Ví dụ mô phỏng ở mục 2.2.7. Bộ lọc chỉ so sánh ba lịch có sẵn. Giờ về và giá trong ví dụ chưa được nhà cung cấp xác nhận.'
          : 'Illustration from §2.2.7. These controls filter three fixed examples. Times and prices are hypothetical.'}
      </p>
    </div>
  )
}

const sources = [
  ['Dữ liệu thành phố', 'City inventory', 'data/portable/city-inventory.json'],
  ['Xử lý hội thoại', 'Chat orchestrator', 'apps/api/app/services/m3/orchestrator.py'],
  ['Lập lịch từ danh mục', 'Catalog planning', 'apps/api/app/services/trip/catalog_plan.py'],
  ['Tìm phương án', 'Search solvers', 'apps/api/app/services/m5/solvers.py'],
  ['Kiểm tra lịch', 'Verification', 'apps/api/app/services/m5/verifier.py'],
  ['Đặt chỗ', 'Bookings', 'apps/api/app/api/routes/bookings.py'],
]

function Chapters() {
  const { vi } = usePrefs()
  useEffect(() => {
    const locate = () => {
      const topic = new URLSearchParams(location.hash.split('?')[1]).get('topic')
      if (!topic) return
      const item = document.getElementById('report-' + topic)
      if (!(item instanceof HTMLDetailsElement)) return
      item.open = true
      const parent = item.parentElement?.closest('details')
      if (parent) parent.open = true
      requestAnimationFrame(() => {
        item.querySelector('summary')?.focus({ preventScroll: true })
        item.scrollIntoView({ behavior: 'instant' })
      })
    }
    locate()
    window.addEventListener('hashchange', locate)
    return () => window.removeEventListener('hashchange', locate)
  }, [])
  return (
    <section>
      <h2>{vi ? 'Đọc báo cáo gốc' : 'Project report and English summaries'}</h2>
      <p>
        {vi
          ? 'Các mục 2.2–2.6 dưới đây giữ nguyên nội dung thuyết minh, bao gồm cả mục tiêu nghiên cứu, đề xuất kinh doanh và số liệu do nhóm báo cáo. Khi cần xác định chức năng đã triển khai, hãy đối chiếu mã nguồn ở trên.'
          : 'Sections 2.2–2.6 cover product goals, proposals and results reported by the authors. Each summary links to the original Vietnamese text. Check the source files above for implemented behavior.'}
      </p>
      <div className="report">
        {report.map((chapter) => (
          <details key={chapter.title}>
            <summary>{vi ? chapter.title : reportEntry(chapter.title).title}</summary>
            {chapter.sections.map((section) => {
              const copy = section.body.map((p, i) => <p key={i}>{p}</p>)
              const original = (
                <details key="vi" className="original-report">
                  <summary>Original text in Vietnamese</summary>
                  <div lang="vi">{copy}</div>
                </details>
              )
              if (!section.title) return vi ? <div key="intro">{copy}</div> : original
              const entry = reportEntry(section.title)
              return (
                <details key={section.title} id={'report-' + section.title.split(' ')[0].slice(0, -1)}>
                  <summary>{vi ? section.title : entry.title}</summary>
                  {vi ? (
                    copy
                  ) : (
                    <>
                      <p>{entry.summary}</p>
                      {original}
                    </>
                  )}
                </details>
              )
            })}
          </details>
        ))}
      </div>
    </section>
  )
}

export default function Guide() {
  const { vi } = usePrefs()
  const t = (v: string, e: string) => (vi ? v : e)
  return (
    <div className="guide">
      <header className="page-head">
        <p className="kicker">UrbanNexaAI / GeoAI</p>
        <h1>{t('Từ yêu cầu đến lịch trình', 'From request to itinerary')}</h1>
        <p className="lead">
          {t(
            'Có thể ghé triển lãm trước lớp gốm lúc 10 giờ và vẫn về chợ trước trưa? Thử đổi ngân sách để xem ràng buộc nào quyết định hành trình.',
            'Can we fit in an exhibition before a 10 AM class and still get back by noon? Change the budget to see which trips remain possible.',
          )}
        </p>
      </header>
      <CaseStudy />
      <section>
        <h2>{t('Trợ lý cần biết điều gì?', 'What does the assistant need?')}</h2>
        <p>
          {t(
            'Từ câu hỏi trên, trợ lý cần nhận ra 500.000 đồng là tổng của cả nhóm, Bến Thành vừa là điểm đi vừa là điểm về, còn lớp gốm là một cuộc hẹn. Ưu tiên hoạt động trong nhà khi mưa chỉ ảnh hưởng cách xếp hạng. Nếu bắt buộc phải xem ảnh, bộ lọc sẽ loại phương án dạo vườn.',
            'The assistant must interpret 500,000 VND as the entire group budget, Bến Thành as both start and end, and pottery as a fixed appointment. Indoor options are a preference in rain. Requiring the exhibition rules out the garden.',
          )}
        </p>
        <p>
          {t(
            'Ứng dụng truyền từng sự kiện hội thoại qua SSE. Lập chuyến từ danh mục và tối ưu lịch có ca là hai luồng riêng. Khi đọc một kết quả, hãy xem nguồn dữ liệu và cảnh báo đi kèm trước khi coi ca học là còn chỗ.',
            'Chat events arrive over SSE. Catalog-based trip planning and slot optimization follow separate paths. Check provenance and warnings before assuming a class has space.',
          )}
        </p>
        <a href="#/concierge">{t('Luồng hội thoại', 'Conversation flow')} →</a>
      </section>
      <section>
        <h2>{t('Từ ô H3 đến cổng vào', 'From H3 cells to entrances')}</h2>
        <p>
          {t(
            'Ô lục giác H3 giúp thu hẹp danh sách điểm gần nhau. Với ô cắt qua nhiều phường, cần xét tọa độ thật của địa điểm cùng ranh giới trong PostGIS. Khi có dữ liệu cổng vào, điểm kết thúc chặng có thể khác tâm của công trình.',
            'H3 narrows the search to nearby places. At ward boundaries, compare the actual point with the polygon in PostGIS. Where an entrance is known, the route can end there instead of at the building centroid.',
          )}
        </p>
        <p>
          {t(
            'Bản dữ liệu ngày 23/12/2026 có 1.087 địa điểm, trong đó 1.076 công khai và 11 ẩn. Bảng tra có 1.905 bản ghi H3 và 4 ranh giới hành chính. Có 187 trải nghiệm và 19.929 ca trong bản xuất. Mọi ca đều dùng để tham khảo vì bản xuất tắt chức năng đặt chỗ.',
            'The 23 December 2026 snapshot lists 1,087 places (1,076 public and 11 hidden), 1,905 H3 lookup records and four administrative boundaries. It includes 187 experiences and 19,929 example slots. Booking is disabled in this export.',
          )}
        </p>
        <a href="#/graph?node=pois">{t('Xem quan hệ dữ liệu', 'Explore data relationships')} →</a>
      </section>
      <section>
        <h2>{t('Đến kịp hay phải bỏ một điểm?', 'Can the next visit fit?')}</h2>
        <p>
          {t(
            'Giờ đến A bằng giờ rời điểm trước D cộng thời gian di chuyển τ theo phương tiện m. Với điểm ghé tự do mở từ o đến c, khách có thể phải đợi tới giờ mở cửa. Cộng thời lượng tham quan d để tìm giờ rời đi.',
            'Arrival A is the previous departure D plus travel time τ for mode m. For a free visit open from o to c, wait until opening if necessary and add the visit duration d.',
          )}
        </p>
        <code className="formula">
          {'A(j) = D(i) + τ(i, j, m, D(i))\nS(j) = max(A(j), o)\nD(j) = S(j) + d ≤ c'}
        </code>
        <p>
          {t(
            'Với ca cố định, đến lúc 10:05 đã trễ lớp 10:00 dù cơ sở vẫn mở. Muốn giữ lớp phải rút ngắn phần trước hoặc bỏ một điểm tùy chọn, rồi kiểm tra lại thời hạn về, số chỗ và chi phí. Trình mô phỏng bên dưới dùng một cặp điểm khác để so sánh ETA đi bộ và xe máy.',
            'A 10:05 arrival misses a 10 AM slot even if the venue is open. Shorten an earlier visit or remove an optional one, then recheck the return deadline, capacity and cost. The route viewer uses a separate pair of places to compare walking and motorbike estimates.',
          )}
        </p>
        <a href="#/digital-twin">{t('So sánh hai tuyến đến Bến Thành', 'Compare routes to Bến Thành')} →</a>
      </section>
      <section>
        <h2>{t('Vì sao có thể ít hơn năm phương án?', 'Why fewer than five plans?')}</h2>
        <p>
          {t(
            'Bộ tối ưu có thuật toán tham lam, tìm kiếm vét cạn cho tập nhỏ và Beam Search để giữ các nhánh triển vọng. Phương án phải qua bước kiểm tra tính khả thi. Nếu chỉ còn hai lịch phù hợp, việc lặp lại chúng sẽ không cho người đi thêm lựa chọn.',
            'The solver includes greedy insertion, exhaustive search for small inputs and beam search to keep promising branches. The verifier checks feasibility. If two valid trips survive, repeating them offers no additional choice.',
          )}
        </p>
        <p>
          {t(
            'Báo cáo đề xuất so sánh mức độ trùng lặp bằng chỉ số Jaccard. Hai lịch cùng ghé hai trong ba địa điểm của mỗi lịch sẽ có hai điểm chung trên bốn điểm khác nhau, tức 0,5. Các trọng số tại mục 2.3.6 là ví dụ nghiên cứu.',
            'The report proposes Jaccard overlap. Two three-stop routes with two shared places have an intersection of two and a union of four, giving 0.5. The weights in §2.3.6 are research examples.',
          )}
        </p>
        <a href="#/planning">{t('Mô phỏng thay đổi lịch', 'Explore replanning')} →</a>
      </section>
      <section>
        <h2>{t('Từ lịch dự kiến đến vận hành', 'From plan to operations')}</h2>
        <p>
          {t(
            'Khách chọn ca trên ứng dụng. Máy chủ kiểm tra quyền, tình trạng và số chỗ khi xử lý yêu cầu đặt. Đối tác quản lý trải nghiệm và ca, điều hành tour lập báo giá, quản trị viên rà soát địa điểm và quyền truy cập. Cần phân biệt một lịch được gợi ý với giao dịch đã xác nhận.',
            'A traveler picks a slot. The server checks permissions, status and capacity when processing a booking. Partners manage experiences and slots, operators prepare quotes, and administrators review places and access. A proposed itinerary is separate from a confirmed transaction.',
          )}
        </p>
        <p>
          {t(
            'Để đánh giá thử nghiệm, có thể so sánh ETA với giờ đến thực tế, đếm số lịch vi phạm ca hoặc ngân sách và đo tỷ lệ gợi ý phù hợp trong nhóm đầu. Mở rộng liên tỉnh, xe điện và các mô hình doanh thu thuộc lộ trình nghiên cứu trong báo cáo.',
            'A pilot can compare ETA with actual arrival times, count slot or budget violations, and measure relevance among top suggestions. Intercity travel, EV support and revenue models are discussed as future work.',
          )}
        </p>
        <a href="#/platform">{t('Xem các vai trò', 'Explore roles')} →</a>
      </section>
      <h2>{t('Đối chiếu mã nguồn', 'Check the implementation')}</h2>
      <div className="source-list">
        {sources.map(([v, e, file]) => (
          <a key={file} href={REPO_URL + '/blob/main/' + file} target="_blank" rel="noreferrer">
            {t(v, e)} <ArrowUpRight size={15} />
          </a>
        ))}
      </div>
      <Chapters />
    </div>
  )
}
