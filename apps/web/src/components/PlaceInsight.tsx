import type { ReactNode } from 'react'
import { useTranslation } from '../i18n'
import { insightGroups, labelName } from '../insightLabels'
import type { PlaceInsight as Insight } from '../types'

const FIT_GROUPS = ['ai', 'gu', 'la', 'khung']
// These only mean something next to the "ask the venue again" note.
const DIET_CODES = ['an:chay', 'an:khong_bo', 'an:di_ung']
const POSITION_CREDITS = {
  osm: ['© OpenStreetMap contributors, ODbL', 'https://www.openstreetmap.org/copyright'],
  overture: ['Overture Maps Foundation, CDLA-Permissive 2.0', 'https://overturemaps.org'],
}

/**
 * What visitors say about a place. `children` is the page's status badge.
 * `showPosition` credits the coordinates, so it is only for places whose position came with the insight.
 */
export function PlaceInsight({ insight, showPosition, children }: { insight: Insight; showPosition?: boolean; children?: ReactNode }) {
  const { t, locale } = useTranslation()
  const told = (codes: string[]) => codes.filter((code) => insight.labels[code] === 'ke')
  const fits = told(insightGroups.filter((group) => FIT_GROUPS.includes(group.id)).flatMap((group) => group.labels.map((label) => label.id)))
  const diet = told(DIET_CODES)
  const month = insight.latest_month?.split('-').reverse().join('/') ?? ''

  const stories = (items: string[]) => items.length > 0 && <ul lang="vi">{items.map((item, i) => <li key={i}>{item}</li>)}</ul>
  const names = (codes: string[]) => codes.length > 0 && <ul className="place-insight-names">{codes.map((code) => <li key={code}>{labelName(code, locale)}</li>)}</ul>
  const [credit, creditUrl] = POSITION_CREDITS[insight.position.source]

  const rows: [string, ReactNode][] = [
    [t('insight.tips'), stories(insight.tips)],
    [t('insight.cautions'), stories(insight.cautions)],
    [t('insight.fits'), names(fits)],
    [insightGroups.find((group) => group.id === 'an')![locale], (diet.length > 0 || insight.diet_note) && <>
      {names(diet)}
      {insight.diet_note && (locale === 'vi' ? <p lang="vi">{insight.diet_note}</p> : <p>{t('insight.dietNote')}</p>)}
    </>],
    [t('insight.position'), showPosition && <a href={creditUrl} target="_blank" rel="noreferrer">{credit}</a>],
  ]

  return (
    <div className="place-insight">
      <div className="place-insight-head">
        {children}
        {insight.people_count > 0 && <span>{t(insight.people_count === 1 ? 'insight.countOne' : 'insight.count', { count: insight.people_count, month })}</span>}
      </div>
      {insight.summary && <>
        <p className="place-lead" lang="vi">{insight.summary}</p>
        {locale !== 'vi' && <p className="place-insight-note">{t('insight.viOnly')}</p>}
        <p className="place-insight-note">{t('insight.byline')}</p>
      </>}
      <dl>{rows.filter(([, value]) => value).map(([term, value]) => <div key={term}><dt>{term}</dt><dd>{value}</dd></div>)}</dl>
    </div>
  )
}
