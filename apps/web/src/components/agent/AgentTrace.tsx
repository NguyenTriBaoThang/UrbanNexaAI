import { CalendarClock, CloudSun, GitCompare, ListChecks, MapPin, Pencil, Route, Ticket, type LucideIcon } from 'lucide-react'
import type { M3ConciergeResponse } from '../../api/m3m5'

type Step = [icon: LucideIcon, hue: string, vi: string, en: string]

/** What the assistant really did for this answer, read from `tools_invoked`. Unknown tools are left out. */
export function AgentTrace({ response, en }: { response: M3ConciergeResponse; en: boolean }) {
  const places = response.poi_cards.length
  const plans = response.plan_previews.length
  const steps: Record<string, Step> = {
    weather_forecast: [CloudSun, 'gold', 'Xem dự báo thời tiết', 'Checked the forecast'],
    search_m1_pois: [MapPin, 'pink', places ? `Tìm được ${places} địa điểm` : 'Tìm địa điểm', places ? `Found ${places} places` : 'Searched places'],
    get_m2_route: [Route, 'teal', 'Tính đường đi', 'Worked out the route'],
    optimize_top5_plans: [ListChecks, 'green', plans ? `Xếp ${plans} lịch trình` : 'Thử xếp lịch trình', plans ? `Built ${plans} itineraries` : 'Tried to build itineraries'],
    compare_top5_plans: [GitCompare, 'plum', 'So sánh các lịch trình', 'Compared itineraries'],
    simulate_time_position: [CalendarClock, 'cobalt', 'Xem bạn ở đâu theo giờ', 'Checked where you will be'],
    evaluate_departure_grid: [CalendarClock, 'cobalt', 'So giờ khởi hành', 'Compared departure times'],
    preview_booking_hold: [Ticket, 'orange', 'Kiểm tra chỗ còn trống', 'Checked availability'],
  }
  if (response.edit_diff_preview) steps.edit = [Pencil, 'orange', 'Soạn thay đổi, chờ bạn duyệt', 'Drafted a change for you to approve']
  const done = [...new Set([...response.tools_invoked, ...(response.edit_diff_preview ? ['edit'] : [])])].filter((tool) => steps[tool])
  if (!done.length) return null
  return (
    <ol className="trace" aria-label={en ? 'What the assistant did' : 'Trợ lý đã làm'}>
      {done.map((tool) => {
        const [Icon, hue, vi, label] = steps[tool]
        return <li key={tool} data-hue={hue}><Icon size={16} aria-hidden="true" />{en ? label : vi}</li>
      })}
    </ol>
  )
}
