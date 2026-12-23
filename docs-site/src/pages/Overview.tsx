import { ArrowRight, GitBranch, CheckCircle2, ShieldCheck, Database, Cpu, Layers, Terminal } from 'lucide-react'
import { usePrefs } from '../atlas/Prefs'
import { capabilitiesFor } from '../data/capabilities'
import { REPO_URL, SRC } from '../data/site'
import { StatusBadge, Src, Callout } from '../components/ui'

export default function Overview() {
  const { vi } = usePrefs()
  const { CAPABILITIES } = capabilitiesFor(vi)
  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <p className="eyebrow mono">
            {vi ? 'Nền tảng GeoAI · Thí điểm tại TP.HCM' : 'Intelligent GeoAI Platform · Ho Chi Minh City Pilot'}
          </p>
          <h1>UrbanNexaAI</h1>
          {vi ? (
            <p lang="vi" className="lead">
              UrbanNexaAI giúp du khách tìm địa điểm, chọn ca trải nghiệm và ghép các chặng thành lịch trình phù
              hợp với thời gian và ngân sách.
            </p>
          ) : (
            <>
              <p className="tagline">
                An Intelligent GeoAI Platform for Urban Discovery, Context-Aware Recommendations, and Slot-Aware
                Itinerary Optimization.
              </p>
              <p className="lead">
                Dual B2C & B2B GeoAI platform combining slot-level availability scheduling, deterministic heuristic
                itinerary planning, multilingual semantic search, ML pricing optimization, and 3D digital twins.
              </p>
            </>
          )}
          <div className="cta">
            <a className="btn primary" href="#/architecture">
              {vi ? 'Kiến trúc' : 'Explore Architecture'} <ArrowRight size={16} aria-hidden />
            </a>
            <a className="btn" href="#/planning">
              {vi ? 'Bộ lập lịch' : 'Planning Engine'} <ArrowRight size={16} aria-hidden />
            </a>
            <a className="btn" href={REPO_URL} target="_blank" rel="noreferrer">
              <GitBranch size={16} aria-hidden /> {vi ? 'Xem trên GitHub' : 'View on GitHub'}
            </a>
          </div>
        </div>
      </section>

      {/* Project Snapshot Card */}
      <section className="page" style={{ paddingTop: 0 }}>
        <div className="card" style={{ borderLeft: '4px solid var(--cyan)', background: 'var(--panel2)' }}>
          <div className="card-head" style={{ marginBottom: 12 }}>
            <h2 style={{ margin: 0, fontSize: '1.25rem', display: 'flex', alignItems: 'center', gap: 8 }}>
              <ShieldCheck size={20} color="var(--cyan)" />{' '}
              {vi ? 'Dữ liệu phiên bản 70c5409' : 'Project snapshot at 70c5409'}
            </h2>
            <span className="mono dim small">
              {vi ? 'Bản lưu 70c5409 · Rà soát ngày 10/12/2026' : 'Tag: legacy (70c5409) · Audited: 2026-12-10'}
            </span>
          </div>
          <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
            <div>
              <p className="mono dim" style={{ fontSize: '0.75rem', textTransform: 'uppercase' }}>
                <CheckCircle2
                  size={13}
                  style={{ display: 'inline', verticalAlign: '-1px', color: 'var(--green)' }}
                />{' '}
                {vi ? 'Kết quả kiểm thử đã ghi nhận' : 'Previously reported tests'}
              </p>
              <p style={{ margin: 0, fontWeight: 600 }}>
                {vi ? '766 kiểm thử máy chủ đều đạt' : '766 Backend Pytest (0 fail)'}
                <br />
                <span className="small dim">
                  {vi ? '18 kiểm thử web · Build Vite thành công' : '18 Web tests · Clean Vite builds'}
                </span>
              </p>
            </div>
            <div>
              <p className="mono dim" style={{ fontSize: '0.75rem', textTransform: 'uppercase' }}>
                <Database size={13} style={{ display: 'inline', verticalAlign: '-1px', color: 'var(--cyan)' }} />{' '}
                {vi ? 'Lược đồ dữ liệu' : 'Database Schema'}
              </p>
              <p style={{ margin: 0, fontWeight: 600 }}>
                PostgreSQL 16 + PostGIS 3.4
                <br />
                <span className="small dim">
                  {vi ? '30 phiên bản Alembic (0001–0030)' : '30 Alembic revisions (0001–0030)'}
                </span>
              </p>
            </div>
            <div>
              <p className="mono dim" style={{ fontSize: '0.75rem', textTransform: 'uppercase' }}>
                <Cpu size={13} style={{ display: 'inline', verticalAlign: '-1px', color: 'var(--amber)' }} />{' '}
                {vi ? 'Mô hình học máy' : 'Active ML Models'}
              </p>
              <p style={{ margin: 0, fontWeight: 600 }}>
                {vi ? 'rule-baseline-v1 (đang xếp hạng)' : 'rule-baseline-v1 (Ranker active)'}
                <br />
                <span className="small dim">
                  {vi ? 'quote-win-xgb (thử nghiệm)' : 'quote-win-xgb (experimental)'}
                </span>
              </p>
            </div>
            <div>
              <p className="mono dim" style={{ fontSize: '0.75rem', textTransform: 'uppercase' }}>
                <Layers size={13} style={{ display: 'inline', verticalAlign: '-1px', color: 'var(--blue)' }} />{' '}
                {vi ? 'Danh mục hệ thống' : 'System Catalogs'}
              </p>
              <p style={{ margin: 0, fontWeight: 600 }}>
                {vi ? 'Bộ câu lệnh 3.2.0 (20 quy trình)' : 'Prompt Catalog v3.2.0 (20 flows)'}
                <br />
                <span className="small dim">
                  {vi ? '33 mô-đun FastAPI · 4 vai trò truy cập' : '33 FastAPI route modules · 4-tier RBAC'}
                </span>
              </p>
            </div>
          </div>
        </div>
      </section>

      <section className="page">
        <h2>{vi ? 'UrbanNexaAI là gì?' : 'What is UrbanNexaAI?'}</h2>
        <div className="two">
          <div>
            <p>
              {vi ? (
                <>
                  Khách đi du lịch cần biết{' '}
                  <em>
                    trải nghiệm nào còn chỗ khi mình đến, phù hợp với thời gian, ngân sách và phương tiện đã chọn?
                  </em>{' '}
                  Bản đồ thường chỉ cho biết địa điểm và giờ mở cửa.
                </>
              ) : (
                <>
                  Traditional travel platforms ask <em>“where can I go?”</em> and display static listings with
                  generic opening hours. UrbanNexaAI solves a real operational problem:{' '}
                  <em>
                    what experiences are actually running and have open capacity right now that fit my time,
                    budget, and travel constraints?
                  </em>
                </>
              )}
            </p>
            <p>
              {vi ? (
                <>
                  Một xưởng gốm vẫn mở cửa khi lớp học đã đầy. UrbanNexaAI tách{' '}
                  <strong>địa điểm → trải nghiệm → ca</strong> để kiểm tra thời gian và số chỗ của từng buổi.
                </>
              ) : (
                <>
                  A venue being open does not guarantee an activity is happening. A pottery workshop or lacquer
                  class runs discrete sessions with limited seats. UrbanNexaAI decomposes travel into a 3-tier
                  hierarchy: <strong>POI → Experience → Slot</strong>, and checks slot availability for scheduled
                  activities.
                </>
              )}
            </p>
            <Callout title={vi ? 'Trải nghiệm theo ca' : 'Scheduled experiences'}>
              {vi ? (
                <>
                  Với hoạt động theo ca, bộ lập lịch cần <Src path="ExperienceSlot" />. Điểm tham quan tự do dùng
                  giờ mở cửa. Hệ thống kiểm tra khung giờ, hạn về, các chặng di chuyển và chi phí trước khi chọn
                  lịch. Xem <Src path={SRC.entities} />.
                </>
              ) : (
                <>
                  For a fixed session the planner needs an <Src path="ExperienceSlot" />. Free visits use opening
                  hours. The deterministic planning engine evaluates hard temporal windows, return deadlines,
                  transport legs via Goong, and budget caps. The verifier checks candidate plans before selection.
                  See <Src path={SRC.entities} />.
                </>
              )}
            </Callout>
          </div>
          <ol className="chain" aria-label={vi ? 'Từ địa điểm đến lịch trình' : 'From place to itinerary'}>
            {[
              [
                'POI',
                vi
                  ? 'Địa điểm có tọa độ PostGIS và trạng thái xác minh'
                  : 'Physical place with PostGIS coordinates and verification state',
              ],
              [
                vi ? 'Trải nghiệm' : 'Experience',
                vi
                  ? 'Hoạt động có thời lượng, giá và nhãn sở thích'
                  : 'Activity hosted at a POI with duration, price & tags',
              ],
              [
                vi ? 'Ca còn chỗ' : 'Available Slot',
                vi
                  ? 'Buổi tổ chức có sức chứa và số chỗ còn lại'
                  : 'Specific session with capacity and reported seat availability',
              ],
              [
                vi ? 'Lịch trình khả thi' : 'Feasible Itinerary',
                vi
                  ? 'Các chặng đã được kiểm tra ngân sách và hạn trở về'
                  : 'Ordered schedule with road route legs, budget checks & return deadline',
              ],
            ].map(([a, b], i) => (
              <li key={a}>
                <span className="mono">0{i + 1}</span>
                <strong>{a}</strong>
                <small>{b}</small>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* Target User Personas */}
      <section className="page">
        <h2>{vi ? 'Nhóm người dùng' : 'Target User Personas'}</h2>
        <div className="grid">
          <article className="card">
            <h3 style={{ color: 'var(--cyan)' }}>{vi ? 'Du khách tự túc' : 'Independent Traveler'}</h3>
            <p>
              {vi
                ? 'Khám phá Sài Gòn, trò chuyện với trợ lý AI, lên lịch một hoặc nhiều ngày, xem địa danh 3D, giữ chỗ và thanh toán qua VNPay hoặc MoMo.'
                : 'Discovers curated Saigon experiences, chats with the AI Concierge, generates slot-aware single/multi-day itineraries, previews 3D city landmarks, and secures row-locked seats with VNPay/MoMo.'}
            </p>
          </article>
          <article className="card">
            <h3 style={{ color: 'var(--green)' }}>{vi ? 'Đơn vị tổ chức trải nghiệm' : 'Experience Provider'}</h3>
            <p>
              {vi
                ? 'Nghệ nhân, đầu bếp và chủ xưởng công bố số chỗ, duyệt yêu cầu đặt và dùng trợ lý điều chỉnh ca có xác nhận.'
                : 'Local artisans, culinary hosts, and workshop operators who manage session capacities, publish real-time slot availability, approve booking requests, and use signed AI slot assistants.'}
            </p>
          </article>
          <article className="card">
            <h3 style={{ color: 'var(--amber)' }}>{vi ? 'Đơn vị điều hành tour' : 'B2B Tour Operator'}</h3>
            <p>
              {vi
                ? 'Quản lý bảng giá theo hợp đồng, xây dựng báo giá đoàn, ước tính khả năng chốt bằng XGBoost và kiểm soát biên lợi nhuận.'
                : 'Inbound agencies and corporate travel planners managing contracted supplier rate cards, building custom group quotations, and optimizing pricing with XGBoost win-rate models and margin guardrails.'}
            </p>
          </article>
          <article className="card">
            <h3 style={{ color: 'var(--blue)' }}>{vi ? 'Quản trị viên' : 'System Administrator'}</h3>
            <p>
              {vi
                ? 'Duyệt địa điểm, phát hiện và gộp bản ghi trùng, quản lý tích hợp có mã hóa Fernet và theo dõi nhật ký.'
                : 'Platform operators managing POI verification queues, fuzzy duplicate POI detection and merging, Fernet-encrypted third-party integrations, and operational audit trails.'}
            </p>
          </article>
        </div>
      </section>

      {/* Enterprise Tech Stack Table */}
      <section className="page">
        <h2>{vi ? 'Công nghệ sử dụng' : 'Complete Technology Stack'}</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{vi ? 'Phân hệ' : 'Tier'}</th>
                <th>{vi ? 'Thành phần' : 'Component'}</th>
                <th>{vi ? 'Công nghệ và thư viện' : 'Technologies & Libraries'}</th>
                <th>{vi ? 'Vị trí mã nguồn' : 'Repository Location'}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">{vi ? 'Ứng dụng web' : 'Web App'}</th>
                <td>{vi ? 'Giao diện du khách' : 'Traveler Client'}</td>
                <td>React 19, TypeScript, Vite 8, Three.js (WebGL), Goong JS, Leaflet</td>
                <td>
                  <Src path="apps/web/src/" />
                </td>
              </tr>
              <tr>
                <th scope="row">{vi ? 'Cổng vận hành' : 'Portal App'}</th>
                <td>{vi ? 'Cổng đối tác và điều hành' : 'Partner & Operator Portal'}</td>
                <td>
                  {vi
                    ? 'React 19, TypeScript, Vite, Tailwind CSS, Lucide và phân tách theo tổ chức'
                    : 'React 19, TypeScript, Vite, Tailwind CSS, Lucide icons (Multi-tenant)'}
                </td>
                <td>
                  <Src path="apps/portal/src/" />
                </td>
              </tr>
              <tr>
                <th scope="row">{vi ? 'Tài liệu' : 'Documentation'}</th>
                <td>{vi ? 'Trang tài liệu kỹ thuật' : 'Technical Docs Site'}</td>
                <td>
                  {vi
                    ? 'React 19, TypeScript, Vite 8, Three.js, 3d-force-graph và điều hướng bằng dấu # trên GitHub Pages'
                    : 'React 19, TypeScript, Vite 8, Three.js, 3d-force-graph, hash routing for GitHub Pages'}
                </td>
                <td>
                  <Src path="docs-site/src/" />
                </td>
              </tr>
              <tr>
                <th scope="row">{vi ? 'Cổng API' : 'API Gateway'}</th>
                <td>{vi ? 'Máy chủ REST và SSE' : 'Backend REST & SSE'}</td>
                <td>Python 3.12/3.13, FastAPI, Pydantic v2, Starlette SSE, Uvicorn</td>
                <td>
                  <Src path="apps/api/app/" />
                </td>
              </tr>
              <tr>
                <th scope="row">{vi ? 'Cơ sở dữ liệu' : 'Database'}</th>
                <td>{vi ? 'Dữ liệu quan hệ và không gian' : 'Relational & Spatial Core'}</td>
                <td>
                  {vi
                    ? 'PostgreSQL 16, PostGIS 3.4, SQLAlchemy 2 và Alembic'
                    : 'PostgreSQL 16, PostGIS 3.4, SQLAlchemy 2, Alembic migrations'}
                </td>
                <td>
                  <Src path="apps/api/migrations/versions/" />
                </td>
              </tr>
              <tr>
                <th scope="row">{vi ? 'Định tuyến' : 'Geospatial Routing'}</th>
                <td>{vi ? 'Kết nối dịch vụ tìm đường' : 'Road Routing Adapter'}</td>
                <td>
                  {vi
                    ? 'Goong Directions, Valhalla khi bật đi bộ và dịch vụ mô phỏng cho kiểm thử'
                    : 'Goong Directions, Valhalla for configured walking routes, deterministic test provider'}
                </td>
                <td>
                  <Src path="apps/api/app/services/routing_service.py" />
                </td>
              </tr>
              <tr>
                <th scope="row">{vi ? 'Báo giá doanh nghiệp' : 'B2B Quoting'}</th>
                <td>{vi ? 'Tính giá và lợi nhuận' : 'Pricing & Margin Engine'}</td>
                <td>
                  {vi
                    ? 'Tổng hợp bảng giá, kiểm tra ngưỡng MarginGuard và đối soát hóa đơn'
                    : 'Rate-card matrix rollups, MarginGuard floor protection, invoice reconciliation'}
                </td>
                <td>
                  <Src path="apps/api/app/services/quote/" />
                </td>
              </tr>
              <tr>
                <th scope="row">{vi ? 'Học máy' : 'Machine Learning'}</th>
                <td>{vi ? 'Xếp hạng, E5, dự báo chốt giá' : 'Ranker, E5, Win Model'}</td>
                <td>rule-baseline-v1, sentence-transformers (multilingual-e5-base), XGBoost</td>
                <td>
                  <Src path="models/" />
                </td>
              </tr>
              <tr>
                <th scope="row">{vi ? 'Bảo mật và phân quyền' : 'Security & RBAC'}</th>
                <td>{vi ? 'Xác thực và mã hóa' : 'Auth & Encryption'}</td>
                <td>
                  {vi
                    ? 'Băm mật khẩu Argon2id, JWT RS256, TOTP, mã hóa Fernet và phân quyền theo bốn vai trò'
                    : 'Argon2id passwords, RS256 JWT, TOTP MFA, Fernet encryption, 4-tier RBAC'}
                </td>
                <td>
                  <Src path="apps/api/app/api/permissions.py" />
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      {/* Core Capabilities */}
      <section className="page">
        <h2>{vi ? 'Chức năng và mã nguồn' : 'Core Capabilities & Evidence'}</h2>
        <p className="lead">
          {vi
            ? 'Mỗi chức năng có đường dẫn đến mã nguồn, trạng thái kiểm thử và giới hạn kỹ thuật.'
            : 'Audited against the active repository source code. Each capability cites its implementation file, verified status, and technical constraints.'}
        </p>
        <div className="grid">
          {CAPABILITIES.map((c) => (
            <article className="card" key={c.title}>
              <div className="card-head">
                <h3 style={{ margin: 0, fontSize: '1rem' }}>{c.title}</h3>
                <StatusBadge status={c.status} />
              </div>
              <p style={{ marginTop: 8 }}>{c.body}</p>
              {c.caveat && (
                <p className="caveat">
                  {vi ? 'Lưu ý · ' : 'Constraint: '}
                  {c.caveat}
                </p>
              )}
              <Src path={c.evidence} />
            </article>
          ))}
        </div>
      </section>

      {/* Quick Start Guide */}
      <section className="page">
        <h2>{vi ? 'Chạy dự án' : 'Developer Quick Start'}</h2>
        <div className="card" style={{ background: 'var(--panel2)', border: '1px solid var(--line)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
            <Terminal size={18} color="var(--cyan)" />
            <strong className="mono" style={{ color: 'var(--text)' }}>
              {vi ? 'Cài đặt trên máy' : 'Local Environment Setup'}
            </strong>
          </div>
          <pre
            className="mono small"
            style={{ margin: 0, overflowX: 'auto', color: 'var(--text)', lineHeight: 1.6 }}
          >
            {`# ${vi ? 'Chỉ chạy tài liệu từ thư mục gốc' : 'Documentation only, from the repository root'}
Set-Location docs-site
npm ci
npm run dev -- --host 127.0.0.1

# ${vi ? 'Chạy toàn bộ ứng dụng từ thư mục gốc bằng PowerShell' : 'Full application, from the repository root in PowerShell'}
# ${vi ? 'Chuẩn bị .env, thông tin cơ sở dữ liệu và khóa xác thực theo README.md' : 'Prepare .env, database credentials and auth keys as in README.md first.'}
docker compose config --quiet
docker compose up --build -d
docker compose ps

# ${vi ? 'Chạy thủ công sau khi cấu hình môi trường Python và cơ sở dữ liệu' : 'Manual setup, after configuring a Python environment and database'}
Set-Location apps/api
python -m alembic upgrade head
python -m scripts.sync_rbac
python -m pytest tests/
python -m uvicorn app.main:app --reload --port 8000

# ${vi ? 'Mỗi ứng dụng mở một cửa sổ dòng lệnh riêng tại thư mục gốc' : 'Two other terminals, each starting from the repository root'}
Set-Location apps/web
npm ci
npm run dev

Set-Location apps/portal
npm ci
npm run dev`}
          </pre>
        </div>
        <p>
          <a href={REPO_URL + '#readme'}>
            {vi
              ? 'Cài đặt, khóa xác thực và phục hồi danh mục →'
              : 'Full setup, authentication keys and catalog restore →'}
          </a>
        </p>
      </section>
    </>
  )
}
