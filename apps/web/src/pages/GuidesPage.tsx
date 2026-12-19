import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight, BookOpen, CalendarDays, Clock3, Compass, MapPin, Search, Sparkles } from 'lucide-react'
import { useEntityView } from '../analytics'
import { contentApi } from '../api/content'
import { TiltCard3D } from '../components/3d/TiltCard3D'
import { ArticleCard } from '../components/content/ArticleCard'
import { SimpleMarkdown } from '../components/content/SimpleMarkdown'
import '../components/content/content.css'
import { useTranslation } from '../i18n'
import type { Article, ArticleSummary } from '../types'

// Built-in Saigon editorial handbook articles used as an instant fallback if the database has no articles yet.
const CURATED_SAIGON_GUIDES: Article[] = [
  {
    id: 'guide-kien-truc-sai-gon',
    slug: 'mot-ngay-dao-buoc-kien-truc-sai-gon',
    title: 'Một ngày dạo bước Sài Gòn cổ kính: Từ Nhà thờ Đức Bà đến Bưu điện Trung tâm',
    category: 'Kiến trúc & Di sản',
    cover_url: '/images/places/district1/way_39514793.jpg',
    excerpt:
      'Lộ trình đi bộ thong thả qua trục Công xã Paris – Đồng Khởi để cảm nhận trọn vẹn vẻ đẹp kiến trúc Đông Dương hơn một thế kỷ giữa lòng Quận 1.',
    published_at: '2026-12-19T08:00:00+07:00',
    status: 'published',
    updated_at: '2026-12-19T08:00:00+07:00',
    body:
      '## Nhịp thở di sản giữa trung tâm Quận 1\n\nBuổi sáng từ **07:30 đến 10:00** là khoảng thời gian lý tưởng nhất để bắt đầu chuyến dạo bộ quanh quảng trường Công xã Paris. Ánh nắng sớm làm nổi bật sắc gạch đỏ của **Nhà thờ Đức Bà Sài Gòn** và mặt tiền vàng ấm áp của **Bưu điện Trung tâm Sài Gòn**.\n\n### Gợi ý lộ trình đi bộ 3 tiếng\n\n- **08:00 — Công trường Công xã Paris**: Thưởng thức cà phê sáng và ngắm cụm kiến trúc biểu tượng.\n- **08:45 — Bưu điện Trung tâm Sài Gòn**: Chiêm ngưỡng mái vòm khung sắt và bản đồ Sài Gòn xưa.\n- **09:45 — Đường sách Nguyễn Văn Bình & Đồng Khởi**: Ghé hiệu sách dưới tán cây xanh rồi tản bộ về **Nhà hát Thành phố**.',
  },
  {
    id: 'guide-ca-phe-hem',
    slug: 'van-hoa-ca-phe-hem-va-goc-nho-quan-1',
    title: 'Văn hóa cà phê hẻm Sài Gòn: Những góc nhỏ bình yên giữa lòng phố thị',
    category: 'Cà phê & Đời sống',
    cover_url: '/images/places/district1/way_801950766.jpg',
    excerpt:
      'Bước qua một con hẻm nhỏ hay cầu thang chung cư cũ, bạn sẽ bắt gặp một Sài Gòn rất khác: chậm rãi, thơm mùi cà phê rang mới và đầy chất thơ.',
    published_at: '2026-12-19T07:00:00+07:00',
    status: 'published',
    updated_at: '2026-12-19T07:00:00+07:00',
    body:
      '## Khi những con hẻm kể chuyện Sài Gòn\n\nLinh hồn của văn hóa cà phê Sài Gòn nằm ẩn mình trong các con hẻm rợp bóng mát hoặc trên tầng cao của những khu chung cư xưa quanh Nguyễn Huệ, Tôn Thất Đạm, Pasteur và Lý Tự Trọng.\n\n- **Cà phê sáng sớm bên hiên phố**: Hòa vào nhịp sống đầu ngày với ly bạc xỉu hoặc cà phê đen đá.\n- **Quán nhỏ trong chung cư cổ**: Ngồi bên ban công nhìn xuống dòng xe tấp nập.\n- **Cà phê thủ công buổi chiều**: Thưởng thức hạt Arabica Cầu Đất pha phin truyền thống.',
  },
  {
    id: 'guide-hoang-hon-bach-dang',
    slug: 'hoang-hon-ben-bach-dang-va-duong-ven-song',
    title: 'Đón hoàng hôn Bến Bạch Đằng & hành trình dạo mát ven sông Sài Gòn',
    category: 'Trải nghiệm ven sông',
    cover_url: '/images/saigon-sunset-hero.jpg',
    excerpt:
      'Khoảnh khắc mặt trời lặn dần sau đường chân trời Quận 1 và ánh đèn phản chiếu trên mặt sông Sài Gòn luôn là ký ức đáng nhớ nhất trong ngày.',
    published_at: '2026-12-19T06:00:00+07:00',
    status: 'published',
    updated_at: '2026-12-19T06:00:00+07:00',
    body:
      '## Khung giờ vàng bên bờ sông Sài Gòn\n\nTừ **16:45 đến 18:30**, gió sông thổi vào **Công viên Bến Bạch Đằng** mát rượi, trong khi **Bitexco Tower** và **Landmark 81** bắt đầu lên đèn.\n\n- **16:45**: Tản bộ từ Phố đi bộ Nguyễn Huệ ra Bến Bạch Đằng.\n- **17:15**: Ngắm tàu buýt đường sông (Saigon Waterbus) lướt qua mặt nước vàng cam.\n- **18:30**: Thưởng thức bữa tối gần khu vực Hàm Nghi – Hồ Tùng Mậu.',
  },
  {
    id: 'guide-am-thuc-ben-thanh',
    slug: 'ban-do-am-thuc-cho-ben-thanh-va-mon-ngon-ban-dia',
    title: 'Bản đồ ẩm thực quanh Chợ Bến Thành: Ăn gì chuẩn vị người Sài Gòn?',
    category: 'Ẩm thực bản địa',
    cover_url: '/images/places/district1/way_39514795.jpg',
    excerpt:
      'Từ bún riêu, bánh bèo, gỏi cuốn đến những ly chè mát lạnh — cẩm nang chọn món ngon và khung giờ ghé thăm khu vực Chợ Bến Thành.',
    published_at: '2026-12-18T18:00:00+07:00',
    status: 'published',
    updated_at: '2026-12-18T18:00:00+07:00',
    body:
      '## Biểu tượng giao thương và ẩm thực hơn trăm năm\n\n**Chợ Bến Thành** là thiên đường ẩm thực thu nhỏ quy tụ hương vị khắp ba miền ngay trung tâm Quận 1.\n\n- **08:00 – 10:30**: Điểm tâm truyền thống và mua đặc sản trà, cà phê.\n- **11:30 – 13:30**: Thưởng thức bún thịt nướng, bánh xèo, gỏi cuốn tôm thịt và chè Nam Bộ.\n- **Sau 18:00**: Phố ẩm thực đêm Phan Bội Châu – Phan Chu Trinh sôi động.',
  },
]

export function GuidesPage() {
  const { locale } = useTranslation()
  const vi = locale === 'vi'
  const [articles, setArticles] = useState<ArticleSummary[] | null>(null)
  const [category, setCategory] = useState('')
  const [query, setQuery] = useState('')

  useEffect(() => {
    contentApi
      .articles()
      .then((rows) => setArticles(rows.length > 0 ? rows : CURATED_SAIGON_GUIDES))
      .catch(() => setArticles(CURATED_SAIGON_GUIDES))
  }, [])

  const sourceList = articles ?? []
  const categories = useMemo(() => [...new Set(sourceList.map((a) => a.category))], [sourceList])
  const visible = sourceList.filter(
    (a) =>
      (!category || a.category === category) &&
      `${a.title} ${a.excerpt} ${a.category}`.toLowerCase().includes(query.toLowerCase())
  )

  const featured = !category && !query.trim() && visible.length > 0 ? visible[0] : null
  const restArticles = featured ? visible.slice(1) : visible

  return (
    <div className="page-wrap guides-magazine-page" style={{ paddingTop: 18, paddingBottom: 72 }}>
      {/* Editorial Header Banner */}
      <header className="guides-hero-header">
        <div className="guides-hero-copy">
          <span className="saigon-eyebrow">
            <BookOpen size={13} style={{ display: 'inline', marginRight: 6 }} aria-hidden="true" />
            {vi ? 'Tạp chí & Kinh nghiệm bản địa' : 'Saigon Editorial Handbook'}
          </span>
          <h1 className="page-heading-3d" style={{ marginTop: 4 }}>
            {vi ? 'Cẩm nang khám phá Sài Gòn' : 'Saigon Travel Guides'}
          </h1>
          <p className="page-subtext-3d" style={{ marginTop: 8, maxWidth: 640, color: 'var(--sg-ink-secondary)' }}>
            {vi
              ? 'Những lộ trình đi bộ đẹp nhất, góc cà phê hẻm yên bình, kinh nghiệm chọn khung giờ tham quan và câu chuyện văn hóa giữa lòng thành phố.'
              : 'Curated walking routes, hidden alley cafés, best visiting hours, and cultural stories from the heart of Saigon.'}
          </p>
        </div>

        <div className="guides-quick-links">
          <Link to="/places" className="saigon-section-link">
            <MapPin size={15} aria-hidden="true" />
            <span>{vi ? 'Danh mục địa điểm' : 'Browse places'}</span>
          </Link>
          <Link to="/chat" className="saigon-section-link" style={{ background: 'var(--sg-primary)', color: '#fff', borderColor: 'var(--sg-primary)' }}>
            <Sparkles size={15} aria-hidden="true" />
            <span>{vi ? 'Nhờ AI gợi ý lịch trình' : 'Ask AI Concierge'}</span>
          </Link>
        </div>
      </header>

      {/* Search & Category Filter Bar */}
      <div className="guides-filter-bar">
        <label className="guides-search-input-wrap">
          <Search size={16} aria-hidden="true" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={vi ? 'Tìm chủ đề, địa danh, món ăn…' : 'Search topics, landmarks, food…'}
          />
        </label>

        <div className="guides-cat-pills" role="tablist" aria-label={vi ? 'Chuyên mục cẩm nang' : 'Guide categories'}>
          {['', ...categories].map((item) => {
            const active = category === item
            return (
              <button
                key={item || 'all'}
                type="button"
                role="tab"
                aria-selected={active}
                className={`guides-cat-pill ${active ? 'active' : ''}`}
                onClick={() => setCategory(item)}
              >
                {item || (vi ? 'Tất cả chuyên mục' : 'All topics')}
              </button>
            )
          })}
        </div>
      </div>

      {articles === null ? (
        <div className="loading-state-3d" style={{ marginTop: 32 }}>
          <span className="loader-orbit" />
        </div>
      ) : visible.length === 0 ? (
        <div className="places-empty-box" style={{ marginTop: 28 }}>
          <h3>{vi ? 'Không tìm thấy bài viết trùng khớp' : 'No matching guides found'}</h3>
          <p>{vi ? 'Hãy thử từ khóa khác hoặc xem toàn bộ chuyên mục cẩm nang Sài Gòn.' : 'Try another keyword or reset the topic filter.'}</p>
          <button
            type="button"
            className="btn-primary-3d"
            onClick={() => {
              setQuery('')
              setCategory('')
            }}
          >
            {vi ? 'Xem tất cả bài viết' : 'Show all guides'}
          </button>
        </div>
      ) : (
        <>
          {/* Featured Lead Story (3D Tilt Magazine Cover) */}
          {featured && (
            <TiltCard3D maxTilt={4} scale={1.008} className="guides-featured-tilt">
              <Link to={`/guides/${featured.slug}`} className="guides-featured-card">
                <div className="guides-featured-media">
                  <img
                    src={featured.cover_url || '/images/saigon-sunset-hero.jpg'}
                    alt={featured.title}
                    className="guides-featured-img"
                  />
                  <span className="guides-featured-badge travel-depth-z2">
                    <Compass size={13} aria-hidden="true" />
                    <span>{vi ? 'Bài viết tiêu điểm' : 'Featured Story'}</span>
                  </span>
                </div>

                <div className="guides-featured-body travel-depth-z1">
                  <div className="guides-featured-meta">
                    <span className="saigon-place-category">{featured.category}</span>
                    <span className="guides-read-time">
                      <Clock3 size={13} aria-hidden="true" />
                      <span>{vi ? '4 phút đọc' : '4 min read'}</span>
                    </span>
                  </div>

                  <h2 className="guides-featured-title">{featured.title}</h2>
                  {featured.excerpt && <p className="guides-featured-excerpt">{featured.excerpt}</p>}

                  <span className="guides-featured-cta">
                    <span>{vi ? 'Đọc bài cẩm nang' : 'Read full guide'}</span>
                    <ArrowRight size={16} aria-hidden="true" />
                  </span>
                </div>
              </Link>
            </TiltCard3D>
          )}

          {/* Grid of Guide Articles */}
          {restArticles.length > 0 && (
            <div className="content-grid" style={{ marginTop: 28 }}>
              {restArticles.map((article) => (
                <ArticleCard key={article.id} article={article} />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}

export function GuidePage() {
  const { slug = '' } = useParams()
  const { locale } = useTranslation()
  const vi = locale === 'vi'
  const [article, setArticle] = useState<Article | null>(null)
  const [missing, setMissing] = useState(false)

  useEffect(() => {
    setArticle(null)
    setMissing(false)
    contentApi
      .article(slug)
      .then(setArticle)
      .catch(() => {
        const fallback = CURATED_SAIGON_GUIDES.find((g) => g.slug === slug)
        if (fallback) {
          setArticle(fallback)
        } else {
          setMissing(true)
        }
      })
  }, [slug])

  useEntityView(article ? { entity_type: 'article', entity_id: article.id } : null)

  return (
    <article className="content-page" style={{ paddingTop: 20, paddingBottom: 72 }}>
      <Link to="/guides" className="place-back-pill" style={{ display: 'inline-flex', marginBottom: 20 }}>
        <ArrowLeft size={15} /> <span>{vi ? 'Quay lại Cẩm nang Sài Gòn' : 'Back to Saigon Guides'}</span>
      </Link>
      {missing && (
        <p className="review-text" style={{ marginTop: 24 }}>
          {vi ? 'Không tìm thấy bài viết.' : 'Guide not found.'}
        </p>
      )}
      {!article && !missing && (
        <div className="loading-state-3d">
          <span className="loader-orbit" />
        </div>
      )}
      {article && (
        <div className="guide-detail-paper">
          <div className="content-meta" style={{ marginBottom: 12 }}>
            <span className="saigon-place-category">{article.category}</span>
            {article.published_at && (
              <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center', fontSize: 13, color: 'var(--sg-ink-muted)' }}>
                <CalendarDays size={14} />
                {new Date(article.published_at).toLocaleDateString(vi ? 'vi-VN' : 'en-GB')}
              </span>
            )}
          </div>
          <h1 className="content-title" style={{ color: 'var(--sg-ink)' }}>{article.title}</h1>
          {article.cover_url && (
            <img
              className="content-cover"
              src={article.cover_url}
              alt={article.title}
              style={{ borderRadius: 18, marginTop: 18, marginBottom: 22 }}
            />
          )}
          {article.excerpt && (
            <p className="prose-content" style={{ fontWeight: 600, fontSize: '1.08rem', color: 'var(--sg-ink)', marginBottom: 18 }}>
              {article.excerpt}
            </p>
          )}
          <SimpleMarkdown source={article.body} />

          <div className="guide-detail-footer-cta">
            <div>
              <strong>{vi ? 'Bạn muốn đi thử lộ trình này?' : 'Want to try this route today?'}</strong>
              <p>{vi ? 'Nhờ Trợ lý AI sắp xếp khung giờ và chi phí phù hợp cho nhóm của bạn.' : 'Let AI Concierge tailor the schedule and budget for your group.'}</p>
            </div>
            <Link
              to={`/chat?prompt=${encodeURIComponent(vi ? `Gợi ý lịch trình theo bài: ${article.title}` : `Plan a trip inspired by: ${article.title}`)}`}
              className="place-action-btn-route"
              style={{ width: 'auto', padding: '10px 18px' }}
            >
              <Sparkles size={15} />
              <span>{vi ? 'Tạo lịch trình ngay' : 'Plan with AI'}</span>
            </Link>
          </div>
        </div>
      )}
    </article>
  )
}
