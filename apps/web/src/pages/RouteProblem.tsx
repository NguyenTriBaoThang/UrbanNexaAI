import { Link } from 'react-router-dom'
import { LivingPhoto } from '../components/cinema/LivingPhoto'
import { useTranslation } from '../i18n'

/** Shown for an unknown address, and when a page fails to load or crashes. */
export function RouteProblem({ crashed = false }: { crashed?: boolean }) {
  const en = useTranslation().locale === 'en'
  return (
    <div className="night-window">
      <LivingPhoto src="/cinema/saigon-sm.webp" rain focus={[.55, .3]} />
      <h1>{crashed ? (en ? 'Road closed' : 'Đường tạm đóng') : (en ? 'No such street' : 'Không có đường này')}</h1>
      <p>{crashed
        ? (en ? 'This page did not load. Your saved trips are not affected. Reload to try again.' : 'Trang này chưa tải được. Các chuyến đi đã lưu không bị ảnh hưởng. Hãy tải lại trang.')
        : (en ? 'The address may be mistyped, or the page has moved.' : 'Địa chỉ có thể bị gõ nhầm hoặc trang đã chuyển đi.')}</p>
      <div className="action-row">
        {crashed && <button type="button" className="btn-mark" onClick={() => location.reload()}>{en ? 'Reload' : 'Tải lại'}</button>}
        <Link to="/" className={crashed ? 'btn-line' : 'btn-mark'}>{en ? 'Back to home' : 'Về trang chủ'}</Link>
        <Link to="/places" className="btn-line">{en ? 'Browse places' : 'Xem địa điểm'}</Link>
      </div>
    </div>
  )
}
