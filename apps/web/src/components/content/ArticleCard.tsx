import { Link } from 'react-router-dom'
import type { ArticleSummary } from '../../types'

export function ArticleCard({ article }: { article: ArticleSummary }) {
  return (
    <Link to={`/guides/${article.slug}`} className="article-card">
      <img src={article.cover_url || '/cinema/post-sm.webp'} alt="" loading="lazy" />
      <h3>{article.title}</h3>
      {article.excerpt && <p>{article.excerpt}</p>}
      <small>{article.category}</small>
    </Link>
  )
}
