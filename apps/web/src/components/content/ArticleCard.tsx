import { Link } from 'react-router-dom'
import { TiltCard3D } from '../3d/TiltCard3D'
import type { ArticleSummary } from '../../types'

export function ArticleCard({ article }: { article: ArticleSummary }) {
  return (
    <TiltCard3D maxTilt={6} scale={1.015} className="saigon-place-tilt-wrap">
      <Link to={`/guides/${article.slug}`} className="article-card" style={{ height: '100%' }}>
        {article.cover_url ? (
          <img src={article.cover_url} alt="" loading="lazy" />
        ) : (
          <img alt="" src="/logo.png" style={{ objectFit: 'contain', padding: 24 }} />
        )}
        <div className="article-card-body travel-depth-z1">
          <span className="article-card-category">{article.category}</span>
          <h3>{article.title}</h3>
          {article.excerpt && <p>{article.excerpt}</p>}
        </div>
      </Link>
    </TiltCard3D>
  )
}
