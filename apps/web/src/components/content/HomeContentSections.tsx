import { areaLabel } from '../../categories'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { contentApi } from '../../api/content'
import { useTranslation } from '../../i18n'
import type { HomeContent } from '../../types'
import { ArticleCard } from './ArticleCard'
import './content.css'

/** Banners, place collections and guides published from the admin portal. Renders nothing until there is content. */
export function HomeContentSections() {
  const { locale } = useTranslation()
  const [content, setContent] = useState<HomeContent | null>(null)
  useEffect(() => { contentApi.home().then(setContent).catch(() => setContent(null)) }, [])
  if (!content) return null
  const vi = locale === 'vi'

  return (
    <>
      {content.banners.length > 0 && (
        <section className="content-section">
          <div className="banner-rail">
            {content.banners.map((banner) => {
              const external = /^https:\/\//.test(banner.link_url)
              const inner = (
                <>
                  <img src={banner.image_url} alt="" loading="lazy" />
                  <div className="banner-card-body"><h3>{banner.title}</h3>{banner.subtitle && <p>{banner.subtitle}</p>}</div>
                </>
              )
              return external
                ? <a key={banner.id} href={banner.link_url} className="banner-card" target="_blank" rel="noreferrer">{inner}</a>
                : <Link key={banner.id} to={banner.link_url} className="banner-card">{inner}</Link>
            })}
          </div>
        </section>
      )}

      {content.collections.map((collection) => (
        <section key={collection.id} className="content-section">
          <h2>{collection.title}</h2>
          {collection.description && <p className="content-lead">{collection.description}</p>}
          <div className="places-editorial-grid">
            {collection.places.map((place) => (
              <Link key={place.id} to={`/places/${place.id}`} className="place-card">
                <span className="place-photo">{place.image_url && <img src={place.image_url} alt="" loading="lazy" />}</span>
                <h3><span className="plate">{place.name}</span></h3>
                <p className="place-addr">{areaLabel(place.district) || 'TP. Hồ Chí Minh'}</p>
              </Link>
            ))}
          </div>
        </section>
      ))}

      {content.articles.length > 0 && (
        <section className="content-section">
          <div className="home-head">
            <h2>{vi ? 'Đọc trước khi đi' : 'Read before you go'}</h2>
            <Link to="/guides" className="btn-line">{vi ? 'Tất cả cẩm nang' : 'All guides'}</Link>
          </div>
          <div className="content-grid">
            {content.articles.slice(0, 3).map((article) => <ArticleCard key={article.id} article={article} />)}
          </div>
        </section>
      )}
    </>
  )
}
