import { usePrefs } from '../atlas/Prefs'
import { examplesFor } from '../data/extra'
import { PageHeader, Callout, Src, StatusBadge } from '../components/ui'

const Flow = ({ steps, label }: { steps: string[]; label: string }) => (
  <ol className="flow" aria-label={label}>
    {steps.map((s) => (
      <li key={s}>{s}</li>
    ))}
  </ol>
)

export default function ML() {
  const { vi } = usePrefs()
  const { FEATURES, QUOTE_WIN_FEATURES, PROMPTS } = examplesFor(vi)

  return (
    <section className="page">
      <PageHeader
        eyebrow="Machine Learning"
        title="Semantic retrieval, ranking, and B2B pricing"
        lead="Four specialized ML components with bounded responsibilities. None of them decides schedule feasibility or overrides business safety guardrails."
      />

      {/* 1. Multilingual E5 Semantic Search */}
      <h2>
        {vi ? '1. Tìm kiếm ngữ nghĩa đa ngôn ngữ E5' : '1. Semantic retrieval (Multilingual E5)'}{' '}
        <StatusBadge status="partial" />
      </h2>
      <Flow
        label={vi ? 'Tìm theo ngữ nghĩa' : 'Semantic retrieval'}
        steps={[
          vi ? 'Yêu cầu của khách' : 'Traveler Query',
          'multilingual-e5-base (CPU)',
          vi ? 'Độ tương đồng cosin' : 'Cosine Similarity',
          vi ? 'Tìm ứng viên' : 'Candidate Retrieval',
        ]}
      />
      <p>
        {vi ? (
          <>
            Khi gọi <code>GET /api/experience-search?semantic=true</code>, hệ thống thêm tiền tố{' '}
            <code>query:</code> vào truy vấn và <code>passage:</code> vào mô tả. E5 chạy trên CPU cục bộ với{' '}
            <code>local_files_only=True</code>. Xem <Src path="apps/api/app/services/e5_search_service.py" />.
          </>
        ) : (
          <>
            Used by <code>GET /api/experience-search?semantic=true</code>. Queries are prefixed <code>query:</code>{' '}
            and catalog passages <code>passage:</code>. Model inference runs strictly locally on CPU with{' '}
            <code>local_files_only=True</code>, ensuring zero traveler query leakage to external third-party cloud
            APIs. Source: <Src path="apps/api/app/services/e5_search_service.py" />.
          </>
        )}
      </p>
      <Callout tone="note" title={vi ? 'Cài đặt và tải mô hình' : 'Setup & Download'}>
        {vi ? (
          <>
            Tải trọng số bằng <Src path="scripts/download_e5_model.py" />. Nếu thiếu trọng số hoặc thư viện học
            máy, hệ thống lọc theo từ khóa và nhãn.
          </>
        ) : (
          <>
            Model weights are downloadable via <Src path="scripts/download_e5_model.py" />. When model weights are
            absent or optional ML dependencies are not installed, the catalog automatically falls back to keyword
            and tag filtering.
          </>
        )}
      </Callout>

      {/* 2. Candidate Ranker */}
      <h2>
        {vi ? '2. Xếp hạng ứng viên và thử nghiệm XGBoost' : '2. Candidate ranker (Baseline & XGBoost pilot)'}{' '}
        <StatusBadge status="experimental" />
      </h2>
      <Flow
        label={vi ? 'Xếp hạng' : 'Ranking'}
        steps={[
          vi ? 'Ứng viên khả thi' : 'Feasible Candidates',
          vi ? '15 đặc trưng (ranker-features-v2)' : '15 Features (ranker-features-v2)',
          vi ? 'Phân thứ tự' : 'Tie-Break Ranker',
          vi ? 'Lịch đã sắp xếp' : 'Ordered Schedule',
        ]}
      />
      <p>
        {vi ? (
          <>
            Bộ xếp hạng phân thứ tự khi nhiều ứng viên cùng đáp ứng ca sớm nhất. Mặc định dùng{' '}
            <code>rule-baseline-v1</code>. Mô hình XGBoost với mục tiêu <code>rank:ndcg</code> đang thử nghiệm.
          </>
        ) : (
          <>
            The candidate ranker breaks ties among feasible candidates at the earliest available time slot.{' '}
            <strong>
              Production default active model is <code>rule-baseline-v1</code>
            </strong>
            . An experimental XGBoost model (<code>rank:ndcg</code>) is maintained as a research pilot.
          </>
        )}
      </p>

      <div className="table-wrap">
        <table>
          <caption className="sr-only">
            {vi ? '15 đặc trưng để xếp hạng ứng viên' : 'The 15 candidate ranker features'}
          </caption>
          <thead>
            <tr>
              <th>#</th>
              <th>{vi ? 'Tên đặc trưng' : 'Feature Name'}</th>
              <th>{vi ? 'Ý nghĩa' : 'Semantic Meaning'}</th>
            </tr>
          </thead>
          <tbody>
            {FEATURES.map(([n, t], i) => (
              <tr key={n}>
                <td>{i + 1}</td>
                <th scope="row" className="mono">
                  {n}
                </th>
                <td>{t}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="dim">
        {vi ? 'Định nghĩa tại' : 'Feature definitions in'} <Src path="apps/api/app/services/ranker_features.py" />.
      </p>

      <Callout tone="warn" title={vi ? 'Kiểm soát dữ liệu gán nhãn yếu' : 'Weak-Label Safety Gate'}>
        {vi ? (
          <>
            Dữ liệu <code>data/ranking/</code> dùng nhãn tổng hợp chưa được con người xác minh (
            <code>dataset_status=weak_synthetic</code>). Hệ thống mặc định dùng <code>rule-baseline-v1</code>. Thử
            XGBoost cần bật <code>ALLOW_UNVERIFIED_RANKER=true</code>.
          </>
        ) : (
          <>
            The ranking training dataset in <code>data/ranking/</code> has synthetic weak labels without human
            ground-truth provenance (<code>dataset_status=weak_synthetic</code>). Consequently, production strictly
            loads <code>rule-baseline-v1</code> by default, quarantining the XGBoost model unless explicitly
            overridden with <code>ALLOW_UNVERIFIED_RANKER=true</code>.
          </>
        )}
      </Callout>

      {/* 3. B2B Tour Quote Win-Rate Model */}
      <h2>
        {vi ? '3. Dự báo khả năng chốt báo giá tour' : '3. Tour quote win-rate model (B2B Pricing)'}{' '}
        <StatusBadge status="experimental" />
      </h2>
      <Flow
        label={vi ? 'Tối ưu khả năng chốt giá' : 'Quote Win Optimization'}
        steps={[
          vi ? 'Yêu cầu báo giá' : 'RFP Parameters',
          vi ? 'Ma trận giá' : 'Rate-Card Matrix',
          vi ? '18 đặc trưng' : '18 Win Features',
          'XGBoost P(win)',
          vi ? 'Kiểm tra lợi nhuận' : 'MarginGuard Check',
        ]}
      />
      <p>
        {vi ? (
          <>
            Mô hình dùng 18 đặc trưng để ước tính xác suất khách doanh nghiệp và đại lý chấp nhận báo giá{' '}
            <code>P(win)</code>. Bộ tối ưu cân đối lợi nhuận với khả năng chốt hợp đồng.
          </>
        ) : (
          <>
            Predicts client acceptance probability <code>P(win)</code> for corporate and agency tour quotations
            across 18 features, allowing the pricing optimizer to maximize expected margin without pricing out
            prospective clients.
          </>
        )}
      </p>

      <div className="table-wrap">
        <table>
          <caption className="sr-only">
            {vi ? 'Các đặc trưng của mô hình dự báo chốt báo giá' : 'The 18 quote win model features'}
          </caption>
          <thead>
            <tr>
              <th>#</th>
              <th>{vi ? 'Tham số' : 'Feature Parameter'}</th>
              <th>{vi ? 'Mô tả' : 'Description'}</th>
            </tr>
          </thead>
          <tbody>
            {QUOTE_WIN_FEATURES.map(([n, t], i) => (
              <tr key={n}>
                <td>{i + 1}</td>
                <th scope="row" className="mono">
                  {n}
                </th>
                <td>{t}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <h3 style={{ color: 'var(--cyan)' }}>
          {vi ? 'Kết quả kiểm thử hồi cứu trên 3.622 báo giá' : 'Test Set Backtest Results (3,622 Test Quotes)'}
        </h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{vi ? 'Chiến lược giá' : 'Pricing Strategy'}</th>
                <th>{vi ? 'Lợi nhuận kỳ vọng (VND)' : 'Expected Profit (VND)'}</th>
                <th>{vi ? 'So với mức cộng cố định 25%' : 'Vs Fixed 25% Markup'}</th>
                <th>{vi ? 'Tỷ lệ chốt kỳ vọng' : 'Expected Win Rate'}</th>
                <th>{vi ? 'Biên lợi nhuận trung bình' : 'Avg Quoted Margin'}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">fixed_25pct_markup</th>
                <td>{vi ? '5.449.526.147 ₫' : '5,449,526,147 ₫'}</td>
                <td>{vi ? '+0,0% (mốc so sánh)' : '+0.0% (Baseline)'}</td>
                <td>{vi ? '31,7%' : '31.7%'}</td>
                <td>{vi ? '20,5%' : '20.5%'}</td>
              </tr>
              <tr style={{ background: 'rgba(34, 211, 238, 0.08)' }}>
                <th scope="row" style={{ color: 'var(--cyan)' }}>
                  {vi ? 'optimizer_balanced (đang dùng)' : 'optimizer_balanced (Active)'}
                </th>
                <td style={{ fontWeight: 600, color: 'var(--green)' }}>
                  {vi ? '5.968.957.526 ₫' : '5,968,957,526 ₫'}
                </td>
                <td style={{ fontWeight: 600, color: 'var(--green)' }}>{vi ? '+9,5%' : '+9.5%'}</td>
                <td>{vi ? '24,6%' : '24.6%'}</td>
                <td>{vi ? '26,6%' : '26.6%'}</td>
              </tr>
              <tr>
                <th scope="row">optimizer_max_profit</th>
                <td>{vi ? '5.846.774.251 ₫' : '5,846,774,251 ₫'}</td>
                <td>{vi ? '+7,3%' : '+7.3%'}</td>
                <td>{vi ? '20,9%' : '20.9%'}</td>
                <td>{vi ? '29,4%' : '29.4%'}</td>
              </tr>
              <tr>
                <th scope="row">{vi ? 'oracle_max_profit (xác suất thực)' : 'oracle_max_profit (True P)'}</th>
                <td>{vi ? '6.273.466.859 ₫' : '6,273,466,859 ₫'}</td>
                <td>{vi ? '+15,1% (lý thuyết)' : '+15.1% (Theoretical)'}</td>
                <td>{vi ? '27,4%' : '27.4%'}</td>
                <td>{vi ? '24,2%' : '24.2%'}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="dim small" style={{ marginTop: 8 }}>
          {vi ? (
            <>
              Trong thử nghiệm trước, ngoại suy ngoài vùng dữ liệu huấn luyện làm giảm 5,9% lợi nhuận. Bộ tối ưu
              giới hạn mức giá theo <Src path="price_support.price_ratio_cost_max" /> và kiểm tra biên lợi nhuận
              tối thiểu tại <Src path="apps/api/app/services/quote/margin_guard.py" />.
            </>
          ) : (
            <>
              <strong>Extrapolation Guard:</strong> Unconstrained tree models extrapolation beyond training
              boundaries caused a 5.9% loss in legacy prototypes. The production optimizer strictly enforces price
              grid boundaries (<Src path="price_support.price_ratio_cost_max" />) and corporate margin floors via{' '}
              <Src path="apps/api/app/services/quote/margin_guard.py" />.
            </>
          )}
        </p>
      </div>

      {/* 4. Explainability */}
      <h2>{vi ? '4. Giải thích kết quả và độ tin cậy' : '4. Explainability & Trust Metrics'}</h2>
      <p>
        {vi ? (
          <>
            Trường <code>explanation</code> gồm các mã lý do <code>reason_codes</code>, sở thích được giữ{' '}
            <code>preserved_intents</code>, sở thích bị bỏ <code>lost_intents</code>, độ bất định{' '}
            <code>uncertainty</code> và trạng thái dữ liệu <code>data_status</code>.
          </>
        ) : (
          <>
            Itinerary responses carry an <code>explanation</code> payload: <code>reason_codes</code>,{' '}
            <code>preserved_intents</code>, <code>lost_intents</code>, <code>uncertainty</code>, and{' '}
            <code>data_status</code> (verified, stale, simulated, or unverified).
          </>
        )}
      </p>
      <div
        className="why"
        role="group"
        aria-label={vi ? 'Giải thích minh họa bằng dữ liệu mẫu' : 'Illustrative explanation (not model output)'}
      >
        <p className="mono dim">
          {vi ? 'Ví dụ về mức đóng góp của từng yếu tố' : 'Illustrative Decision Attribution Score'}
        </p>
        {[
          [vi ? 'Mức khớp ngữ nghĩa' : 'Semantic relevance', vi ? 'Cao' : 'High', 92],
          [vi ? 'Khớp khung giờ' : 'Time slot fit', vi ? 'Cao' : 'High', 88],
          [vi ? 'Thời gian di chuyển' : 'Transport ETA', vi ? 'Thấp' : 'Low', 20],
          [vi ? 'Số chỗ đã xác minh' : 'Verified capacity', vi ? 'Cao' : 'High', 95],
          [vi ? 'Ngưỡng lợi nhuận' : 'Margin floor margin', vi ? 'Tối ưu' : 'Optimal', 85],
        ].map(([k, v, w]) => (
          <div className="meter" key={k as string}>
            <span>{k}</span>
            <span className="bar">
              <i style={{ width: `${w}%` }} />
            </span>
            <strong>{v}</strong>
          </div>
        ))}
      </div>

      {/* 5. Flood Risk Model */}
      <h2>
        {vi ? '5. Mô hình nghiên cứu rủi ro ngập' : '5. Flood risk model (Offline Research Prototype)'}{' '}
        <StatusBadge status="partial" />
      </h2>
      <p>
        {vi ? (
          <>
            <code>POST /api/ml/flood-risk</code> dự báo rủi ro theo từng đoạn đường. Khi thiếu dữ liệu quan sát,
            kết quả là <code>unknown</code>.
          </>
        ) : (
          <>
            <code>POST /api/ml/flood-risk</code> serves batch segment probability inference. When coverage
            observation is missing, the response explicitly defaults to <code>unknown</code> rather than assuming
            safety.
          </>
        )}
      </p>
      <Callout tone="warn" title={vi ? 'Tình trạng thử nghiệm' : 'Prototype Status'}>
        {vi
          ? 'Trọng số mô hình ngập chưa được đưa vào Git và chưa tích hợp vào đồ thị định tuyến đang hoạt động.'
          : 'Flood model weights are not committed to git and are not wired into the active road routing graph.'}
      </Callout>

      {/* 6. Prompt Catalog v3.2.0 */}
      <h2>
        {vi ? '6. Bộ câu lệnh 3.2.0 cho 20 quy trình' : '6. Prompt catalog v3.2.0 (20 Specialized Workflows)'}
      </h2>
      <p>
        {vi
          ? 'Mỗi mẫu lệnh được quản lý phiên bản bằng Markdown. Pydantic kiểm tra kết quả. Khi chưa cấu hình khóa API, dịch vụ dùng quy tắc trích xuất cục bộ.'
          : 'Every prompt is versioned in Markdown and returns strictly validated Pydantic models. When an LLM API key is not configured, the service falls back to deterministic rule extraction.'}
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{vi ? 'Mã quy trình' : 'Prompt Workflow ID'}</th>
              <th>{vi ? 'Mục đích và cấu trúc đầu ra' : 'Specialized Purpose & Output Schema'}</th>
            </tr>
          </thead>
          <tbody>
            {PROMPTS.map(([n, t]) => (
              <tr key={n}>
                <th scope="row" className="mono">
                  {n}
                </th>
                <td>{t}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="dim">
        {vi ? 'Nơi lưu câu lệnh' : 'Prompts stored in'} <Src path="apps/api/app/prompts/v3_2_0/" />.
      </p>
    </section>
  )
}
