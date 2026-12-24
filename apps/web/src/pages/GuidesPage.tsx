import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Search } from 'lucide-react'
import { useEntityView } from '../analytics'
import { contentApi } from '../api/content'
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
      'Lộ trình đi bộ thong thả qua trục Công xã Paris, Đồng Khởi để cảm nhận trọn vẹn vẻ đẹp kiến trúc Đông Dương hơn một thế kỷ giữa lòng Quận 1.',
    published_at: '2026-12-19T08:00:00+07:00',
    body:
      '## Nhịp thở di sản giữa trung tâm Quận 1\n\nBuổi sáng từ **07:30 đến 10:00** là khoảng thời gian lý tưởng nhất để bắt đầu chuyến dạo bộ quanh quảng trường Công xã Paris. Ánh nắng sớm làm nổi bật sắc gạch đỏ của **Nhà thờ Đức Bà Sài Gòn** và mặt tiền vàng ấm áp của **Bưu điện Trung tâm Sài Gòn**.\n\n### Gợi ý lộ trình đi bộ 3 tiếng\n\n- **08:00, Công trường Công xã Paris**: Thưởng thức cà phê sáng và ngắm cụm kiến trúc biểu tượng.\n- **08:45, Bưu điện Trung tâm Sài Gòn**: Chiêm ngưỡng mái vòm khung sắt và bản đồ Sài Gòn xưa.\n- **09:45, Đường sách Nguyễn Văn Bình & Đồng Khởi**: Ghé hiệu sách dưới tán cây xanh rồi tản bộ về **Nhà hát Thành phố**.',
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
    body:
      '## Khung giờ vàng bên bờ sông Sài Gòn\n\nTừ **16:45 đến 18:30**, gió sông thổi vào **Công viên Bến Bạch Đằng** mát rượi, trong khi **Bitexco Tower** và **Landmark 81** bắt đầu lên đèn.\n\n- **16:45**: Tản bộ từ Phố đi bộ Nguyễn Huệ ra Bến Bạch Đằng.\n- **17:15**: Ngắm tàu buýt đường sông (Saigon Waterbus) lướt qua mặt nước vàng cam.\n- **18:30**: Thưởng thức bữa tối gần khu vực Hàm Nghi - Hồ Tùng Mậu.',
  },
  {
    id: 'guide-am-thuc-ben-thanh',
    slug: 'ban-do-am-thuc-cho-ben-thanh-va-mon-ngon-ban-dia',
    title: 'Bản đồ ẩm thực quanh Chợ Bến Thành: Ăn gì chuẩn vị người Sài Gòn?',
    category: 'Ẩm thực bản địa',
    cover_url: '/images/places/district1/way_39514795.jpg',
    excerpt:
      'Từ bún riêu, bánh bèo, gỏi cuốn đến những ly chè mát lạnh: cẩm nang chọn món ngon và khung giờ ghé thăm khu vực Chợ Bến Thành.',
    published_at: '2026-12-18T18:00:00+07:00',
    body:
      '## Biểu tượng giao thương và ẩm thực hơn trăm năm\n\n**Chợ Bến Thành** là thiên đường ẩm thực thu nhỏ quy tụ hương vị khắp ba miền ngay trung tâm Quận 1.\n\n- **08:00-10:30**: Điểm tâm truyền thống và mua đặc sản trà, cà phê.\n- **11:30-13:30**: Thưởng thức bún thịt nướng, bánh xèo, gỏi cuốn tôm thịt và chè Nam Bộ.\n- **Sau 18:00**: Phố ẩm thực đêm Phan Bội Châu - Phan Chu Trinh sôi động.',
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
    <div className="page-wrap">
      <header className="page-head">
        <h1>{vi ? 'Cẩm nang khám phá Sài Gòn' : 'Saigon Travel Guides'}</h1>
        <p>
          {vi
            ? 'Lộ trình đi bộ, cà phê trong hẻm, giờ nên ghé và chuyện của từng khu phố.'
            : 'Walking routes, alley cafés, the best hours to visit and the story of each quarter.'}
        </p>
      </header>

      <div className="guides-filter-bar">
        <label className="places-editorial-search">
          <Search size={16} aria-hidden="true" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={vi ? 'Tìm chủ đề, địa danh, món ăn…' : 'Search topics, landmarks, food…'}
          />
        </label>

        <div className="guides-cat-strip" role="tablist" aria-label={vi ? 'Chuyên mục cẩm nang' : 'Guide categories'}>
          {['', ...categories].map((item) => {
            const active = category === item
            return (
              <button
                key={item || 'all'}
                type="button"
                role="tab"
                aria-selected={active}
                className={`cat-pill-btn ${active ? 'cat-pill-active' : ''}`}
                onClick={() => setCategory(item)}
              >
                {item || (vi ? 'Tất cả chuyên mục' : 'All topics')}
              </button>
            )
          })}
        </div>
      </div>

      {articles === null ? (
        <div className="nx-skeleton nx-route-load" role="status" aria-label={vi ? 'Đang tải' : 'Loading'} />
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
              {featured && (
            <Link to={`/guides/${featured.slug}`} className="guide-lead">
              <img src={featured.cover_url || '/cinema/post.webp'} alt="" />
              <div>
                <h2>{featured.title}</h2>
                {featured.excerpt && <p>{featured.excerpt}</p>}
                <small>{featured.category}</small>
              </div>
            </Link>
          )}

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
    <article className="page-wrap guide">
      <Link to="/guides" className="back-link">
        <ArrowLeft size={16} aria-hidden="true" /> {vi ? 'Cẩm nang' : 'Guides'}
      </Link>
      {missing && (
        <p className="review-text" style={{ marginTop: 24 }}>
          {vi ? 'Không tìm thấy bài viết.' : 'Guide not found.'}
        </p>
      )}
      {!article && !missing && (
        <div className="nx-skeleton nx-route-load" role="status" aria-label={vi ? 'Đang tải' : 'Loading'} />
      )}
      {article && (
        <>
          <h1>{article.title}</h1>
          <p className="guide-meta">
            {article.category}
            {article.published_at && `, ${new Date(article.published_at).toLocaleDateString(vi ? 'vi-VN' : 'en-GB')}`}
          </p>
          {article.cover_url && <img className="guide-cover" src={article.cover_url} alt="" />}
          {article.excerpt && <p className="guide-lede">{article.excerpt}</p>}
          <SimpleMarkdown source={article.body} />

          <Link
            to={`/chat?prompt=${encodeURIComponent(vi ? `Gợi ý lịch trình theo bài: ${article.title}` : `Plan a trip inspired by: ${article.title}`)}`}
            className="btn-plate"
          >
            {vi ? 'Lập lịch trình theo bài này' : 'Plan a trip from this guide'}
          </Link>
        </>
      )}
    </article>
  )
}
