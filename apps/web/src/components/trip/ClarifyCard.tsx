import { useState } from 'react'
import { useTranslation } from '../../i18n'
import { toAnswers, type Answers, type Question } from '../../api/trips'

const optionNames: Record<string, string> = {
  'xe-may': 'Rental scooter', grab: 'Ride-hailing', 'xe-may-rieng': 'Own motorbike', 'o-to-rieng': 'Own car',
  'may-bay': 'Plane', 'xe-khach': 'Coach', tau: 'Train', 'tu-lai': 'Driving',
}

export default function ClarifyCard({ questions, busy, onSubmit }: {
  questions: Question[]; busy: boolean; onSubmit: (answers: Answers) => void
}) {
  const en = useTranslation().locale === 'en'
  const [form, setForm] = useState<Record<string, string>>({})
  const set = (k: string, v: string) => setForm((f) => ({ ...f, [k]: v }))
  const chip = (k: string, v: string, label: string) => (
    <button key={v} type="button" aria-pressed={form[k] === v} onClick={() => set(k, form[k] === v ? '' : v)}
      className={`min-h-10 rounded-md border px-3 text-sm ${form[k] === v
        ? 'border-emerald-700 bg-emerald-700 text-white' : 'border-stone-300 bg-[var(--bg-surface)]'}`}>{label}</button>
  )
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-3 text-sm">
      {questions.map((q) => (
        <fieldset key={q.field} className="flex flex-col gap-2">
          <legend className="mb-1">
            {en ? (q.field === 'arrival' ? 'How will you arrive and when do you arrive and leave?' : 'How will you get around the city?') : q.text}
          </legend>
          <div className="flex flex-wrap gap-1">
            {q.options.map((o) => chip(q.field === 'arrival' ? 'arrival_mode' : q.field, o.value, en ? optionNames[o.value] ?? o.label : o.label))}
          </div>
          {q.field === 'arrival' && (
            <div className="flex flex-wrap gap-3 text-sm">
              <label className="flex items-center gap-1">{en ? 'Arrive at' : 'Tới lúc'}
                <input type="time" className="min-h-10 rounded border border-stone-300 bg-[var(--bg-surface)] px-2"
                  value={form.arrival_time ?? ''} onChange={(e) => set('arrival_time', e.target.value)} />
              </label>
              <label className="flex items-center gap-1">{en ? 'Depart at' : 'Về lúc'}
                <input type="time" className="min-h-10 rounded border border-stone-300 bg-[var(--bg-surface)] px-2"
                  value={form.departure_time ?? ''} onChange={(e) => set('departure_time', e.target.value)} />
              </label>
            </div>
          )}
        </fieldset>
      ))}
      <div className="flex flex-wrap gap-2">
        <button disabled={busy} onClick={() => onSubmit(toAnswers(form))}
          className="btn-plate">{en ? 'Plan trip' : 'Lên lịch'}</button>
        <button disabled={busy} onClick={() => onSubmit({})}
          className="btn-line">{en ? 'Skip and plan' : 'Bỏ qua, cứ lên lịch'}</button>
      </div>
    </div>
  )
}
