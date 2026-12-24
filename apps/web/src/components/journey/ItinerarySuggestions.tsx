import type { ItinerarySuggestion, ItinerarySuggestions as Suggestions } from '../../api/client'

const styles: Record<string, [string, string, string, string]> = {
  balanced: ['Cân bằng', 'Balanced', 'Ưu tiên khung giờ sớm và độ phù hợp sở thích.', 'Prioritizes earlier slots and interest fit.'],
  budget: ['Ưu tiên tiết kiệm', 'Budget focused', 'Ưu tiên trải nghiệm có chi phí thấp trong các lựa chọn khả thi.', 'Prioritizes lower-cost feasible experiences.'],
  nearby: ['Ưu tiên ít di chuyển', 'Less travel', 'Ưu tiên chặng đi và chặng về ngắn theo API chỉ đường.', 'Prioritizes shorter outward and return travel from the routing API.'],
  relaxed: ['Ưu tiên hoạt động ngắn', 'Shorter activities', 'Ưu tiên hoạt động và chặng di chuyển ngắn.', 'Prioritizes shorter activities and travel legs.'],
  interests: ['Ưu tiên sở thích', 'Interest focused', 'Ưu tiên mức độ phù hợp với sở thích bạn đã chọn.', 'Prioritizes your selected interests.'],
}

export function ItinerarySuggestions({ data, locale, busy, onChoose, onCustomize }: {
  data: Suggestions; locale: 'vi' | 'en'; busy: boolean
  onChoose: (option: ItinerarySuggestion) => void
  onCustomize: (option: ItinerarySuggestion) => void
}) {
  const en = locale === 'en'
  const time = (value: string) => new Date(value).toLocaleTimeString(en ? 'en-GB' : 'vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit' })
  const date = (value: string) => new Date(value).toLocaleDateString(en ? 'en-GB' : 'vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit' })
  const ranked = data.ranking_source === 'ranker' || data.ranking_source === 'ranker+gemini'
  return <div className="routes">
    <h2 id="planner-routes-title">{en ? `${data.returned_count} routes for your choices` : `${data.returned_count} tuyến theo lựa chọn của bạn`}</h2>
    <p className="routes-lead">{en ? 'Prices exclude transport and personal spending. Travel times are estimates and no seat is held yet.' : 'Chi phí chưa gồm đi lại và chi tiêu cá nhân. Thời gian đi là ước tính, chỗ chưa được giữ.'}{' '}
      <span role="status">{data.ranking_source === 'ranker+gemini'
        ? (en ? 'Ordered by Ranker, explained by Gemini.' : 'Ranker xếp thứ tự, Gemini giải thích.')
        : data.ranking_source === 'ranker'
          ? (en ? 'Ordered by Ranker.' : 'Ranker xếp thứ tự.')
          : data.ranking_source === 'gemini'
            ? (en ? 'Ordered by Gemini.' : 'Gemini xếp thứ tự.')
            : (en ? 'Ordered by feasibility rules.' : 'Xếp thứ tự theo điều kiện khả thi.')}</span></p>
    {data.returned_count > 0 && data.returned_count < 5 && <p role="status" className="routes-lead">{en ? 'For more options, widen the time window or remove optional pinned stops.' : 'Muốn có thêm lựa chọn, hãy nới khung giờ hoặc bỏ bớt điểm ghé đã ghim.'}</p>}
    {data.options.length === 0 ? <div className="empty-state-3d" role="status">
      <h3>{en ? 'No feasible route for these settings' : 'Chưa có tuyến khả thi với lựa chọn này'}</h3>
      <p>{en ? 'Try a wider time window, a larger budget, a different travel mode, or remove some pinned stops.' : 'Thử nới khung giờ, tăng ngân sách, đổi phương tiện hoặc bỏ bớt địa điểm ghim.'}</p>
    </div> : <div className="route-grid">
      {data.options.map((option, index) => {
        const plan = option.preview
        const copy = styles[option.style] || styles.balanced
        return <article key={plan.itinerary_id} className="route-option">
          <h3>{copy[en ? 1 : 0]}</h3>
          <p className="route-sum"><strong>{plan.estimated_cost_vnd.toLocaleString('vi-VN')} ₫</strong> {en ? 'per group' : 'cả nhóm'}, {plan.total_travel_min} {en ? 'min travel' : 'phút di chuyển'}</p>
          <p>{option.recommendation_reason || copy[en ? 3 : 2]}</p>
          <ol className="route-line">
            <li>{plan.origin_label}</li>
            {plan.stops.map((stop) => <li key={stop.id} className="is-stop">
              <time dateTime={stop.start_at}>{date(stop.start_at)}, {time(stop.start_at)} – {time(stop.end_at)}</time>
              <strong>{stop.name}</strong>
              <span>{stop.poi.name}</span>
            </li>)}
            <li>{plan.destination_label}{plan.estimated_return_at ? `, ${time(plan.estimated_return_at)}` : ''}</li>
          </ol>
          <div className="route-notes">
            {option.relaxed_experience_names?.length ? <p>{en ? 'Could not fit: ' : 'Không xếp được: '}{option.relaxed_experience_names.join(', ')}.</p> : null}
            {option.relaxed_poi_names?.length ? <p>{en ? 'Pinned places left out: ' : 'Điểm ghim không giữ được: '}{option.relaxed_poi_names.join(', ')}.</p> : null}
            {plan.data_mode !== 'real' && <p>{en ? 'Includes demo or unverified experience data.' : 'Có dữ liệu trải nghiệm mô phỏng hoặc chưa xác minh.'}</p>}
            {plan.stops.some((stop) => !stop.availability_known) && <p>{en ? 'Some availability needs confirmation.' : 'Một số điểm cần xác nhận lại tình trạng chỗ.'}</p>}
            {ranked && <p className="is-quiet">Ranker: {en ? `rank ${index + 1} of ${data.options.length}` : `hạng ${index + 1} trên ${data.options.length}`}</p>}
          </div>
          <button type="button" disabled={busy} onClick={() => onChoose(option)} className="btn-plate">{en ? 'Choose this route' : 'Chọn tuyến này'}</button>
          <button type="button" disabled={busy} onClick={() => onCustomize(option)} className="btn-line">{en ? 'Customize' : 'Tùy chỉnh'}</button>
        </article>
      })}
    </div>}
  </div>
}
