import type { ReactNode } from 'react'
import type { TripTaste } from '../../api/m3m5'
import { useTranslation, type Locale } from '../../i18n'
import { labelName } from '../../insightLabels'
import { tagLabel } from '../../tags'
import { tasteOptions } from '../trip/tripRequest'

/** The answer's name. Handicraft and relaxation are not visitor labels, so their names come from the catalogue's tags. */
export function tasteName(group: string, code: string, locale: Locale): string {
  const id = `${group}:${code}`
  const name = labelName(id, locale)
  return name === id ? tagLabel(code, locale) : name
}

/** Who comes along and what they like. Every answer is optional; pressing one again takes it back. */
export function TastePicker({ taste, onChange }: { taste: TripTaste; onChange: (taste: TripTaste) => void }) {
  const { t, locale } = useTranslation()
  const chip = (code: string, text: string, on: boolean, next: Partial<TripTaste>) => (
    <button key={code} type="button" className="chip" aria-pressed={on} onClick={() => onChange({ ...taste, ...next })}>{text}</button>
  )
  const one = (key: 'companions' | 'identity', group: string) => tasteOptions[key].map((code) =>
    chip(code, tasteName(group, code, locale), taste[key] === code, { [key]: taste[key] === code ? null : code }))
  const many = (key: 'likes' | 'vibe' | 'avoid', group: string) => tasteOptions[key].map((code) => {
    const on = taste[key].includes(code)
    return chip(code, tasteName(group, code, locale), on, { [key]: on ? taste[key].filter((item) => item !== code) : [...taste[key], code] })
  })
  const group = (title: string, chips: ReactNode) => <fieldset><legend>{title}</legend><div>{chips}</div></fieldset>

  return (
    <div className="form-card-3d taste-picker">
      {group(t('planner.companions'), one('companions', 'ai'))}
      {group(t('planner.likes'), many('likes', 'gu'))}
      <details>
        <summary>{t('planner.moreTaste')}</summary>
        {group(t('planner.pace'), tasteOptions.pace.map((pace) => chip(pace, t(`planner.pace.${pace}`), taste.pace === pace, { pace })))}
        {group(t('planner.vibe'), many('vibe', 'kk'))}
        {group(t('planner.avoid'), many('avoid', 'ngai'))}
        {group(t('planner.diet'), chip('chay', t('planner.vegetarian'), taste.vegetarian, { vegetarian: !taste.vegetarian }))}
        {group(t('planner.identity'), one('identity', 'la'))}
      </details>
    </div>
  )
}
