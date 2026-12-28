import { useId, useState, type FormEvent } from 'react'
import { Pencil } from 'lucide-react'
import { useTranslation } from '../../i18n'
import { insightGroups } from '../../insightLabels'
import { factEdits, factForm, type Brief, type Edits, type Fact, type FactForm } from '../trip/assistant'

const COMPANIONS = insightGroups.find((group) => group.id === 'ai')!.labels
const TRANSPORT = [['di_bo', 'Đi bộ', 'On foot'], ['xe_may', 'Xe máy', 'Motorbike'], ['o_to', 'Ô tô riêng', 'Own car'], ['grab', 'Gọi xe', 'Ride-hailing']]
const NAMES = new Set(['date', 'areas'])
const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date())

/** What the assistant took from the request. Guesses say so, and everything can be corrected in place. */
export function Understood({ facts, brief, busy, onEdit }: { facts: Fact[]; brief: Brief | null; busy: boolean; onEdit?: (edits: Edits) => void }) {
  const { locale } = useTranslation()
  const [open, setOpen] = useState(false)
  const en = locale === 'en'
  const said = facts.filter((fact) => fact.said)
  const guessed = facts.filter((fact) => !fact.said).map((fact) => NAMES.has(fact.field) ? fact[locale] : fact[locale].replace(/^./, (c) => c.toLowerCase())).join(', ')
  return (
    <section className="heard" aria-label={en ? 'What I understood' : 'Điều mình đang hiểu'}>
      {said.length > 0 && <ul>{said.map((fact) => <li key={fact.field}>{fact[locale]}</li>)}</ul>}
      {guessed && <p>{en ? 'My guess' : 'Mình đoán'}: {guessed}</p>}
      {onEdit && brief && !open && <button type="button" className="link-btn" disabled={busy} onClick={() => setOpen(true)}><Pencil size={15} aria-hidden="true" />{en ? 'Correct this' : 'Sửa lại'}</button>}
      {open && brief && onEdit && <Form brief={brief} busy={busy} onCancel={() => setOpen(false)} onEdit={(edits) => { setOpen(false); onEdit(edits) }} />}
    </section>
  )
}

function Form({ brief, busy, onEdit, onCancel }: { brief: Brief; busy: boolean; onEdit: (edits: Edits) => void; onCancel: () => void }) {
  const { locale } = useTranslation()
  const en = locale === 'en'
  const tr = (vi: string, english: string) => en ? english : vi
  const [before] = useState(() => factForm(brief))
  const [form, setForm] = useState(before)
  const id = useId()
  const set = (key: keyof FactForm) => (event: { target: { value: string } }) => setForm((current) => ({ ...current, [key]: event.target.value }))
  const edits = factEdits(before, form)
  const submit = (event: FormEvent) => { event.preventDefault(); onEdit(edits) }
  return (
    <form className="heard-form" onSubmit={submit}>
      <label htmlFor={`${id}d`}>{tr('Ngày đi', 'Date')}<input id={`${id}d`} type="date" required min={today()} value={form.date} onChange={set('date')} autoFocus /></label>
      <label htmlFor={`${id}s`}>{tr('Bắt đầu', 'Start')}<input id={`${id}s`} type="time" required value={form.start} onChange={set('start')} /></label>
      <label htmlFor={`${id}e`}>{tr('Về trước (có thể bỏ trống)', 'Back by (optional)')}<input id={`${id}e`} type="time" value={form.end} onChange={set('end')} /></label>
      <label htmlFor={`${id}n`}>{tr('Số người', 'People')}<input id={`${id}n`} type="number" inputMode="numeric" required min={1} max={50} value={form.travelers} onChange={set('travelers')} /></label>
      <label htmlFor={`${id}c`}>{tr('Đi với ai', 'Going with')}<select id={`${id}c`} value={form.companions} onChange={set('companions')}>{COMPANIONS.map((item) => <option key={item.id} value={item.id.slice(3)}>{item[locale]}</option>)}</select></label>
      <label htmlFor={`${id}t`}>{tr('Đi bằng', 'Getting around')}<select id={`${id}t`} value={form.transport} onChange={set('transport')}>{TRANSPORT.map(([code, vi, english]) => <option key={code} value={code}>{tr(vi, english)}</option>)}</select></label>
      <label htmlFor={`${id}b`}>{tr('Tối đa cả nhóm, đồng (có thể bỏ trống)', 'Most the group can spend, VND (optional)')}<input id={`${id}b`} type="number" inputMode="numeric" min={1000} max={1000000000} step={1000} value={form.budget} onChange={set('budget')} /></label>
      <label className="heard-check"><input type="checkbox" checked={form.vegetarian} onChange={(event) => setForm((current) => ({ ...current, vegetarian: event.target.checked }))} />{tr('Ăn chay', 'Vegetarian')}</label>
      <div className="heard-actions">
        <button type="submit" className="btn-mark" disabled={busy || !Object.keys(edits).length}>{tr('Lên lại lịch', 'Plan again')}</button>
        <button type="button" className="btn-line" onClick={onCancel}>{tr('Thôi', 'Cancel')}</button>
      </div>
    </form>
  )
}
