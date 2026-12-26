import { useTranslation } from '../../i18n'

export default function ConfirmCard({ text, busy, onYes, onNo }: {
  text: string; busy: boolean; onYes: () => void; onNo: () => void
}) {
  const { locale } = useTranslation()
  return (
    <div className="flex flex-col gap-2 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-3 text-sm">
      <p>{text}</p>
      <div className="flex gap-2">
        <button type="button" disabled={busy} onClick={onYes}
          className="btn-plate">{locale === 'en' ? 'Apply edit' : 'Xác nhận áp dụng'}</button>
        <button type="button" disabled={busy} onClick={onNo}
          className="btn-line">{locale === 'en' ? 'Keep original' : 'Giữ nguyên'}</button>
      </div>
    </div>
  )
}
