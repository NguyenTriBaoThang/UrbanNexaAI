import { Fragment, useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowRight, Share2, Printer, AlertCircle, Car, Footprints, Copy, Check, Star, RefreshCw, X } from 'lucide-react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  acceptReplan,
  api,
  apiErrorMessage,
  beginBookingCheckout,
  cancelBooking,
  completeItinerary,
  createCollaborationInvite,
  createShareLink,
  getOwnerCollaborationProposals,
  getItinerary,
  getItineraryVersions,
  getMyBookings,
  getNotifications,
  requestReplanAdvice,
  requestBooking,
  revokeCollaborationInvite,
  submitFeedback,
  type ItineraryVersion,
} from '../api/client'
import { MapAdapter, type MapPoint, type MapRoute } from '../components/map/MapAdapter'
import { SimulatedBadge } from '../components/common/StatusBadge'
import { CollaborationPanel } from '../components/itinerary/CollaborationPanel'
import { cautionText, keepOwnerNotes, onlyFreeVisits, priceText, reasonsText, tripTotal, trustText } from '../components/trip/stopFacts'
import { useItineraryCollaboration } from '../hooks/useItineraryCollaboration'
import type { Booking, Itinerary, ItineraryCollaborationEvent, ItineraryEditProposal } from '../types'
import { useAuth } from '../auth'
import { categoryHue } from '../categories'
import { useTranslation } from '../i18n'
import { labelName } from '../insightLabels'
import { tagLabel } from '../tags'

const getReasonCopy = (code: string, locale: string): string => {
  const vi: Record<string, string> = {
    INTENT_MATCH: 'Ưu tiên trải nghiệm khớp chính xác với sở thích bạn đã chọn.',
    WITHIN_BUDGET: 'Chi phí ước tính nằm an toàn trong khoảng ngân sách bạn đặt.',
    SLOT_AVAILABLE: 'Khung giờ trải nghiệm khớp với mốc thời gian di chuyển của chuyến đi.',
    CAPACITY_UNKNOWN: 'Sức chứa chưa được cập nhật chính thức; hãy liên hệ trước khi đến.',
    MOCK_ROUTING: 'Thời gian di chuyển là ước tính theo ma trận mô phỏng, không phải dữ liệu giao thông thời gian thực.',
    VALHALLA_ROUTING: 'Valhalla ước tính thời gian đi bộ trên mạng đường của OpenStreetMap.',
    GOONG_ROUTING: 'Quãng đường và thời gian đến dự kiến lấy từ Goong Directions; đây không phải dữ liệu giao thông trực tiếp.',
    SIMULATED_DATA: 'Dữ liệu trải nghiệm và giá tiền trong bản demo mô phỏng.',
    VERIFIED_DATA: 'POI, hoạt động và khung giờ có nguồn được duyệt, còn hiệu lực tại thời điểm lập lịch.',
    STALE_DATA: 'Một phần bằng chứng đã cũ hoặc hết hạn; cần xác minh lại trước khi đi.',
    UNVERIFIED_DATA: 'Một phần dữ liệu chưa được xác minh nguồn.',
    LOCKED_ACTIVITY: 'Trải nghiệm đã được bạn ghim cố định trong hành trình.',
    RULE_BASELINE_RANKER: 'Xếp hạng dùng quy tắc nhóm mục đích; chưa được kiểm chứng bằng lựa chọn thật của du khách.',
    ML_RANKER: 'Mô hình học máy chỉ sắp xếp các phương án đã vượt qua kiểm tra khả thi.',
    BOOTSTRAP_PILOT_RANKER: 'Ranker pilot học từ nhãn quy tắc yếu; đây là thử nghiệm, chưa chứng minh chất lượng với lựa chọn thật của du khách.',
    COMMUNITY_RATING_SIGNAL: 'Điểm sao cộng đồng là tín hiệu phụ có làm trơn theo số lượt đánh giá; các ràng buộc thời gian, ngân sách và ca vẫn được kiểm tra riêng.',
    WEATHER_FORECAST_USED: 'Dùng dự báo mưa theo ngày của Open-Meteo để Ranker cân nhắc trải nghiệm trong nhà/ngoài trời.',
    RAIN_FORECAST: 'Dự báo có mưa; trải nghiệm trong nhà có thể được ưu tiên hơn.',
    WEATHER_FORECAST_UNAVAILABLE: 'Không có dự báo thời tiết cho ngày này nên thời tiết không được dùng để xếp hạng.',
  }
  const en: Record<string, string> = {
    INTENT_MATCH: 'Prioritized experience perfectly matching your chosen preferences.',
    WITHIN_BUDGET: 'Estimated expense is safely within your group budget limit.',
    SLOT_AVAILABLE: 'Experience timeslot synchronizes with transit schedule.',
    CAPACITY_UNKNOWN: 'Capacity not yet officially reported; please call ahead.',
    MOCK_ROUTING: 'Transit duration is estimated with a simulated routing matrix, not live traffic data.',
    VALHALLA_ROUTING: 'Valhalla estimates walking times on the OpenStreetMap network.',
    GOONG_ROUTING: 'Distance and estimated duration come from Goong Directions; this is not live traffic data.',
    SIMULATED_DATA: 'Experience and pricing data in transparent simulated demo mode.',
    VERIFIED_DATA: 'POIs, experiences, and slots have approved, current source evidence at planning time.',
    STALE_DATA: 'Some evidence is outdated or expired; reconfirm before the trip.',
    UNVERIFIED_DATA: 'Some catalog data has not been source-verified.',
    LOCKED_ACTIVITY: 'Experience pinned and locked by your request.',
    RULE_BASELINE_RANKER: 'Ranking uses intent/category rules; it has not been validated against real traveler choices.',
    ML_RANKER: 'The machine-learning model only orders candidates that already passed feasibility checks.',
    BOOTSTRAP_PILOT_RANKER: 'This pilot ranker learned from weak rule-generated labels; it is experimental and not validated against real traveler choices.',
    COMMUNITY_RATING_SIGNAL: 'Published traveler ratings are a small, sample-smoothed ranking signal; time, budget, and slot feasibility remain separate hard checks.',
    WEATHER_FORECAST_USED: 'Open-Meteo daily rain forecast is used to help the ranker account for indoor and outdoor experiences.',
    RAIN_FORECAST: 'Rain is forecast; indoor experiences may receive a preference adjustment.',
    WEATHER_FORECAST_UNAVAILABLE: 'No forecast was available for this trip date, so weather was not used in ranking.',
  }
  const dict = locale === 'en' ? en : vi
  return dict[code] ?? code.replaceAll('_', ' ')
}

const timeLabel = (value: string, locale: string) =>
  new Intl.DateTimeFormat(locale === 'en' ? 'en-US' : 'vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(new Date(value))

const dateTimeLabel = (value: string, locale: string) =>
  new Intl.DateTimeFormat(locale === 'en' ? 'en-US' : 'vi-VN', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(new Date(value))

const bookingStatusLabel = (status: Booking['status'], locale: string) => {
  const vi: Record<Booking['status'], string> = {
    pending_provider: 'Chờ cơ sở xác nhận', awaiting_payment: 'Cơ sở đã xác nhận · chờ thanh toán',
    confirmed: 'Đã xác nhận', rejected: 'Cơ sở từ chối', cancelled: 'Đã hủy', expired: 'Hết hạn giữ chỗ',
    cancellation_requested: 'Đang yêu cầu hủy/hoàn tiền', refund_pending: 'Chờ xử lý hoàn tiền', refunded: 'Đã hoàn tiền',
  }
  const en: Record<Booking['status'], string> = {
    pending_provider: 'Waiting for provider', awaiting_payment: 'Provider confirmed · payment pending',
    confirmed: 'Confirmed', rejected: 'Rejected by provider', cancelled: 'Cancelled', expired: 'Hold expired',
    cancellation_requested: 'Cancellation/refund requested', refund_pending: 'Refund pending', refunded: 'Refunded',
  }
  return (locale === 'en' ? en : vi)[status]
}

export function ItineraryPage() {
  const { t, locale } = useTranslation()
  const { id = '' } = useParams()
  const location = useLocation()
  const navigate = useNavigate()
  const initial = (location.state as { itinerary?: Itinerary } | null)?.itinerary
  const [itinerary, setItinerary] = useState<Itinerary | null>(initial ?? null)
  const [loading, setLoading] = useState(!initial)
  const [error, setError] = useState('')
  const [selectedId, setSelectedId] = useState('')
  const [copied, setCopied] = useState(false)
  const { user } = useAuth()
  const [canManageCollaboration, setCanManageCollaboration] = useState(false)
  const [inviteActive, setInviteActive] = useState(false)
  const [collaborationInviteUrl, setCollaborationInviteUrl] = useState('')
  const [collaborationProposals, setCollaborationProposals] = useState<ItineraryEditProposal[]>([])
  const [presenceCount, setPresenceCount] = useState(0)
  const [collaborationVersion, setCollaborationVersion] = useState(1)
  const [shareToken, setShareToken] = useState('')
  const [shareUrl, setShareUrl] = useState('')
  const [currentTimeMs, setCurrentTimeMs] = useState(() => Date.now())
  const [notifications, setNotifications] = useState<
    Array<{ event_id: string; itinerary_id: string; stop_id: string; message: string; created_at?: string }>
  >([])
  const [versions, setVersions] = useState<ItineraryVersion[]>([])
  const [reviewText, setReviewText] = useState('')
  const [rating, setRating] = useState(5)
  const [completionBusy, setCompletionBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [bookings, setBookings] = useState<Booking[]>([])
  const [bookingQuantity, setBookingQuantity] = useState(1)
  const [bookingBusyStopId, setBookingBusyStopId] = useState('')
  const [advice, setAdvice] = useState<
    Record<
      string,
      {
        base_version: number
        affected_stop_id: string
        proposals: Array<{
          code: 'B' | 'C'
          title: string
          candidate_experience_id: string
          candidate_slot_id: string
          cost_diff_vnd: number | null
          travel_time_diff_min: number
          estimated_return_time: string
          recommendation_reason_vi: string
          is_recommended: boolean
        }>
      }
    >
  >({})

  // Reads can answer out of order: only the latest one may change the page.
  const latestRead = useRef(0)
  const loadTrip = useCallback(async (publicView?: Itinerary | null) => {
    const read = ++latestRead.current
    try {
      const trip = await getItinerary(id)
      if (read !== latestRead.current) return
      setItinerary(trip)
      setError('')
    } catch (reason) {
      if (read !== latestRead.current) return
      if (!publicView) throw reason
      setItinerary((current) => ({ ...publicView, stops: keepOwnerNotes(publicView.stops, current?.stops ?? []) }))
    } finally {
      if (read === latestRead.current) setLoading(false)
    }
  }, [id])

  const onCollaborationEvent = useCallback((event: ItineraryCollaborationEvent) => {
    if (event.type === 'presence') {
      setPresenceCount(event.count)
    } else if (event.type === 'proposal_created') {
      setCollaborationProposals((items) => [event.proposal, ...items.filter((item) => item.id !== event.proposal.id)])
    } else if (event.type === 'proposal_reviewed') {
      setCollaborationVersion(event.current_version)
      setCollaborationProposals((items) => items.map((item) => item.id === event.proposal.id ? event.proposal : item))
      if (event.error) setNotice(event.error)
    } else if (event.type === 'itinerary_updated') {
      setCollaborationVersion(event.current_version)
      // The event carries the view everyone gets. The owner's reasons and notes come only with their own read.
      void loadTrip(event.itinerary).catch(() => undefined)
      void getItineraryVersions(id).then((rows) => {
        setVersions(rows)
        setCollaborationVersion(rows[rows.length - 1]?.version ?? event.current_version)
      }).catch(() => undefined)
    } else if (event.type === 'error') {
      const key = `collaboration.error.${event.code}`
      const translated = t(key)
      setNotice(translated === key ? event.message : translated)
    }
  }, [id, loadTrip, t])

  const ownerCollaborationSocket = useItineraryCollaboration({
    url: canManageCollaboration && user?.role === 'traveler' && id ? `/api/itineraries/${encodeURIComponent(id)}/collaboration/ws` : null,
    onEvent: onCollaborationEvent,
    identityKey: user?.id,
  })

  async function handleCreateCollaborationInvite() {
    try {
      const response = await createCollaborationInvite(id)
      const absoluteUrl = new URL(response.invite_url, window.location.origin).toString()
      setInviteActive(true)
      setCollaborationInviteUrl(absoluteUrl)
      setNotice(locale === 'en' ? 'Collaboration invite created. Copy and send this link to your group.' : 'Đã tạo link mời cộng tác. Hãy sao chép và gửi link cho mọi người.')
    } catch (reason) {
      setNotice(apiErrorMessage(reason, locale))
    }
  }

  async function handleRevokeCollaborationInvite() {
    try {
      await revokeCollaborationInvite(id)
      setInviteActive(false)
      setCollaborationInviteUrl('')
      setNotice(locale === 'en' ? 'Collaboration invite revoked.' : 'Đã thu hồi link mời cộng tác.')
    } catch (reason) {
      setNotice(apiErrorMessage(reason, locale))
    }
  }

  function handleReviewCollaborationProposal(proposalId: string, decision: 'approve' | 'reject') {
    const sent = ownerCollaborationSocket.send({ type: 'review_proposal', proposal_id: proposalId, decision })
    if (!sent) setNotice(t('collaboration.waitForConnection'))
    return sent
  }

  useEffect(() => {
    if (!id) return
    loadTrip().catch((reason) => setError(apiErrorMessage(reason)))
    return () => { latestRead.current += 1 }
  }, [id, loadTrip])

  useEffect(() => {
    if (itinerary?.group_size) setBookingQuantity(itinerary.group_size)
  }, [itinerary?.itinerary_id])

  useEffect(() => {
    const timer = window.setInterval(() => setCurrentTimeMs(Date.now()), 30_000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    if (!user || !id) return
    getItineraryVersions(id).then((rows) => {
      setVersions(rows)
      setCollaborationVersion(rows[rows.length - 1]?.version ?? 1)
    }).catch(() => setVersions([]))
  }, [id, user?.id])

  useEffect(() => {
    if (!user || user.role !== 'traveler' || !id) {
      setCanManageCollaboration(false)
      setInviteActive(false)
      setCollaborationProposals([])
      return
    }
    let active = true
    getOwnerCollaborationProposals(id)
      .then((result) => {
        if (!active) return
        setCanManageCollaboration(true)
        setInviteActive(result.invite_active)
        setCollaborationVersion(result.current_version)
        setCollaborationProposals(result.proposals)
      })
      .catch(() => {
        if (active) setCanManageCollaboration(false)
      })
    return () => { active = false }
  }, [id, user?.id, user?.role])

  useEffect(() => {
    if (ownerCollaborationSocket.state !== 'connected' || !canManageCollaboration || !id) return
    let active = true
    void loadTrip().catch(() => undefined)
    void getOwnerCollaborationProposals(id).then((result) => {
      if (!active) return
      setInviteActive(result.invite_active)
      setCollaborationVersion(result.current_version)
      setCollaborationProposals(result.proposals)
    }).catch(() => undefined)
    void getItineraryVersions(id).then((rows) => {
      if (!active) return
      setVersions(rows)
    }).catch(() => undefined)
    return () => { active = false }
  }, [ownerCollaborationSocket.state, canManageCollaboration, id, loadTrip])

  useEffect(() => {
    if (!user || user.role !== 'traveler' || !id) {
      setBookings([])
      return
    }
    let active = true
    const returnParams = new URLSearchParams(location.search)
    const returnedPayment = returnParams.get('payment') === 'returned'
    const returnedBookingId = returnParams.get('booking')
    const deadline = Date.now() + 60_000
    let trackingPayment = returnedPayment && Boolean(returnedBookingId)
    const refresh = () => getMyBookings(id).then((rows) => {
      if (!active) return
      setBookings(rows)
      if (trackingPayment && returnedBookingId) {
        const returnedBooking = rows.find((row) => row.id === returnedBookingId)
        if (returnedBooking?.status === 'confirmed') {
          trackingPayment = false
          setNotice(locale === 'en' ? 'Payment was verified by the server; your reservation is confirmed.' : 'Máy chủ đã xác minh thanh toán; yêu cầu đặt chỗ của bạn đã được xác nhận.')
          navigate(location.pathname, { replace: true })
        } else if (returnedBooking?.status === 'refund_pending') {
          trackingPayment = false
          setNotice(locale === 'en' ? 'Payment was received, but the reservation needs manual reconciliation. Please contact support.' : 'Đã nhận thanh toán nhưng đặt chỗ cần được đối soát thủ công. Vui lòng liên hệ hỗ trợ.')
          navigate(location.pathname, { replace: true })
        } else if (returnedBooking?.payment_status === 'failed') {
          trackingPayment = false
          setNotice(locale === 'en' ? 'The payment provider reported that payment did not complete. You can retry checkout.' : 'Cổng thanh toán báo giao dịch chưa hoàn tất. Bạn có thể thử thanh toán lại.')
          navigate(location.pathname, { replace: true })
        } else if (Date.now() >= deadline) {
          trackingPayment = false
          setNotice(locale === 'en' ? 'Payment confirmation is still pending. Refresh your bookings shortly; do not pay again yet.' : 'Thanh toán vẫn đang chờ xác nhận. Hãy tải lại đặt chỗ sau ít phút; chưa thanh toán lại lúc này.')
          navigate(location.pathname, { replace: true })
        }
      }
    }).catch(() => undefined)
    void refresh()
    const timer = window.setInterval(refresh, returnedPayment ? 2000 : 15000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [id, location.pathname, location.search, locale, navigate, user?.id, user?.role])

  useEffect(() => {
    const paymentResult = new URLSearchParams(location.search).get('payment')
    if (paymentResult === 'invalid') {
      setNotice(locale === 'en'
        ? 'The payment return could not be verified. Check the reservation status before trying again.'
        : 'Không xác minh được thông tin quay về từ cổng thanh toán. Hãy kiểm tra trạng thái đặt chỗ trước khi thử lại.')
    } else if (paymentResult === 'returned') {
      setNotice(locale === 'en'
        ? 'Returned from the payment provider. Waiting for the server to verify the payment notification…'
        : 'Đã quay về từ cổng thanh toán. Đang chờ máy chủ xác minh thông báo thanh toán…')
    }
  }, [location.search, locale])

  useEffect(() => {
    if (!user || !id) return
    let active = true
    const refreshAlerts = () =>
      getNotifications()
        .then((rows) => {
          if (active) setNotifications(rows.filter((row) => row.itinerary_id === id))
        })
        .catch(() => undefined)
    void refreshAlerts()
    const timer = window.setInterval(refreshAlerts, 30000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [id, user?.id])

  const handleShare = async () => {
    try {
      const result = await createShareLink(id)
      const absolute = `${window.location.origin}${result.share_url}`
      setShareToken(result.share_token)
      setShareUrl(absolute)
      try {
        await navigator.clipboard.writeText(absolute)
        setCopied(true)
        setTimeout(() => setCopied(false), 2500)
      } catch {
        setNotice(locale === 'en' ? 'Link created below; please copy manually.' : 'Link đã tạo bên dưới; hãy sao chép thủ công.')
      }
    } catch {
      setNotice(locale === 'en' ? 'Sign in with trip owner account to generate shareable link.' : 'Đăng nhập bằng tài khoản chủ lịch để tạo liên kết chia sẻ.')
    }
  }

  async function handleFeedback(event: FormEvent) {
    event.preventDefault()
    try {
      await submitFeedback(id, rating, reviewText)
      setReviewText('')
      setNotice(locale === 'en' ? 'Review submitted successfully! Thank you for your feedback.' : 'Đã gửi đánh giá thành công! Cảm ơn bạn đã phản hồi.')
    } catch (reason) {
      setNotice(apiErrorMessage(reason))
    }
  }

  async function handleCompleteItinerary() {
    setCompletionBusy(true)
    try {
      const completed = await completeItinerary(id)
      setItinerary((current) => current ? {
        ...current,
        feasibility_status: completed.status,
        completed_at: completed.completed_at,
      } : current)
      void loadTrip().catch(() => undefined) // a read from before this must not undo it
      setNotice(locale === 'en'
        ? 'Trip saved as completed. You can now review each place you visited.'
        : 'Đã lưu chuyến đi là hoàn tất. Giờ bạn có thể đánh giá từng địa điểm đã ghé.')
    } catch (reason) {
      setNotice(apiErrorMessage(reason, locale))
    } finally {
      setCompletionBusy(false)
    }
  }

  async function holdStop(stopId: string) {
    setBookingBusyStopId(stopId)
    try {
      const booking = await requestBooking(id, stopId, bookingQuantity)
      setBookings((rows) => [booking, ...rows.filter((row) => row.itinerary_stop_id !== stopId)])
      setNotice(locale === 'en'
        ? 'Seat hold requested. It is not a confirmed booking until the provider responds.'
        : 'Đã gửi yêu cầu giữ chỗ. Đây chưa phải đặt chỗ xác nhận cho tới khi cơ sở phản hồi.')
    } catch (reason) {
      setNotice(apiErrorMessage(reason))
    } finally {
      setBookingBusyStopId('')
    }
  }

  async function cancelReservation(booking: Booking) {
    setBookingBusyStopId(booking.itinerary_stop_id || '')
    try {
      const updated = await cancelBooking(booking.id)
      setBookings((rows) => rows.map((row) => row.id === updated.id ? updated : row))
      setNotice(updated.status === 'cancellation_requested'
        ? (locale === 'en' ? 'Cancellation requested; refund is not complete yet.' : 'Đã gửi yêu cầu hủy; khoản hoàn tiền chưa được xử lý.')
        : (locale === 'en' ? 'Reservation request cancelled.' : 'Đã hủy yêu cầu giữ chỗ.'))
    } catch (reason) {
      setNotice(apiErrorMessage(reason))
    } finally {
      setBookingBusyStopId('')
    }
  }

  async function checkoutBooking(booking: Booking) {
    try {
      const { checkout_url } = await beginBookingCheckout(booking.id)
      window.location.assign(checkout_url)
    } catch (reason) {
      setNotice(apiErrorMessage(reason))
    }
  }

  async function getAdvice(eventId: string) {
    try {
      const result = await requestReplanAdvice(id, eventId)
      setAdvice((old) => ({ ...old, [eventId]: result as unknown as (typeof old)[string] }))
    } catch {
      setNotice(locale === 'en' ? 'Unable to generate replan proposal. Please try again.' : 'Chưa thể tạo gợi ý đổi lịch. Vui lòng thử lại sau.')
    }
  }

  async function acceptProposal(
    eventId: string,
    proposal: NonNullable<(typeof advice)[string]['proposals']>[number]
  ) {
    const selected = advice[eventId]
    if (!selected) return
    try {
      await acceptReplan(id, {
        event_id: eventId,
        affected_stop_id: selected.affected_stop_id,
        candidate_experience_id: proposal.candidate_experience_id,
        candidate_slot_id: proposal.candidate_slot_id,
        proposal_code: proposal.code,
        base_version: selected.base_version,
      })
      setNotice(locale === 'en' ? 'Applied alternative proposal successfully!' : 'Đã áp dụng phương án mới thành công!')
      await loadTrip()
      getItineraryVersions(id).then(setVersions).catch(() => undefined)
      setNotifications((old) => old.filter((item) => item.event_id !== eventId))
    } catch {
      setNotice(locale === 'en' ? 'Proposal no longer feasible or version outdated.' : 'Phương án không còn khả thi hoặc phiên bản lịch đã đổi.')
    }
  }

  const handlePrint = () => {
    window.print()
  }

  if (loading) {
    return (
      <div className="page-wrap" role="status" aria-label={locale === 'en' ? 'Loading itinerary' : 'Đang tải lịch trình'}>
        <div className="nx-skeleton trip-sign-load" />
      </div>
    )
  }

  if (error || !itinerary) {
    return (
      <div className="page-wrap not-found-3d">
        <div className="not-found-card">
          <h1>{locale === 'en' ? 'Unable to load itinerary' : 'Chưa thể tải lịch trình'}</h1>
          <p>{error || (locale === 'en' ? 'Itinerary data not found.' : 'Không tìm thấy dữ liệu cho mã lịch trình này.')}</p>
          <Link to="/planner" className="btn-primary-3d">
            {t('nav.planNow')} <ArrowRight size={17} />
          </Link>
        </div>
      </div>
    )
  }

  const points: MapPoint[] = itinerary.stops.map((stop) => ({
    id: stop.id,
    latitude: stop.poi.latitude,
    longitude: stop.poi.longitude,
    name: stop.name,
    category: stop.category,
    number: stop.position,
  }))
  if (itinerary.origin_latitude != null && itinerary.origin_longitude != null) {
    points.unshift({
      id: 'itinerary-origin', latitude: itinerary.origin_latitude, longitude: itinerary.origin_longitude,
      name: itinerary.origin_label || (locale === 'en' ? 'Trip origin' : 'Điểm xuất phát'), category: locale === 'en' ? 'Origin' : 'Điểm đi',
    })
  }
  if (itinerary.destination_latitude != null && itinerary.destination_longitude != null) {
    points.push({
      id: 'itinerary-destination', latitude: itinerary.destination_latitude, longitude: itinerary.destination_longitude,
      name: itinerary.destination_label || (locale === 'en' ? 'Return destination' : 'Điểm về'), category: locale === 'en' ? 'Destination' : 'Điểm về',
    })
  }
  const mapRoutes: MapRoute[] = (itinerary.routes ?? [])
    .filter((route) => route.geometry && route.geometry.length > 1)
    .map((route, index) => ({
      id: `${route.from_stop_id ?? 'origin'}-${route.to_stop_id ?? 'destination'}-${index}`,
      coordinates: route.geometry!,
    }))

  const activeStop = itinerary.stops.find((stop) => stop.id === selectedId)
  const latestBookingByStop = new Map<string, Booking>()
  for (const booking of bookings) {
    if (booking.itinerary_stop_id && !latestBookingByStop.has(booking.itinerary_stop_id)) {
      latestBookingByStop.set(booking.itinerary_stop_id, booking)
    }
  }
  const lastStop = itinerary.stops[itinerary.stops.length - 1]
  const tripStartAt = itinerary.start_at || itinerary.stops[0]?.start_at
  const estimatedReturnAt = itinerary.estimated_return_at || lastStop?.end_at
  const canCompleteTrip = Boolean(lastStop && new Date(lastStop.end_at).getTime() <= currentTimeMs)
  const totalMinutes = lastStop
    ? Math.round(
        (new Date(estimatedReturnAt || lastStop.end_at).getTime() -
          new Date(tripStartAt || itinerary.stops[0].start_at).getTime()) /
          60000
      )
    : 0

  const tr = (vi: string, en: string) => (locale === 'en' ? en : vi)
  const firstStart = tripStartAt || itinerary.stops[0]?.start_at
  const originLabel = itinerary.origin_label || (itinerary.origin_latitude != null ? tr('Điểm xuất phát', 'Trip origin') : '')
  const destinationLabel = itinerary.destination_label || (itinerary.destination_latitude != null ? tr('Điểm về', 'Return destination') : '')
  const legBetween = (from: string | undefined, to: string | undefined) => itinerary.routes?.find((route) =>
    (route.from_stop_id ?? undefined) === from && (route.to_stop_id ?? undefined) === to)

  const tripState = itinerary.feasibility_status === 'tentative' ? t('itinerary.feasibilityTentative')
    : itinerary.stops.every((stop) => stop.hours_known) ? t('itinerary.feasibilityHigh') : ''
  const simulated = itinerary.stops.some((stop) => stop.data_status === 'simulated')
  // A trip planned by taste holds "gu" codes, an older one the catalogue's tags.
  const interestName = (code: string) => {
    const name = labelName(`gu:${code}`, locale)
    return name === `gu:${code}` ? tagLabel(code, locale) : name
  }

  const renderLeg = (leg: Itinerary['routes'][number] | undefined, hue?: string) => {
    if (!leg) return null
    const expired = Boolean(leg.eta_valid_until && new Date(leg.eta_valid_until).getTime() < currentTimeMs)
    const ageSeconds = leg.eta_calculated_at
      ? Math.max(0, Math.floor((currentTimeMs - new Date(leg.eta_calculated_at).getTime()) / 1000))
      : leg.eta_age_seconds
    const provider = leg.provider === 'goong_directions_v2' ? 'Goong Directions'
      : leg.provider === 'valhalla_pedestrian' ? 'Valhalla'
      : leg.provider === 'mock' ? tr('mô phỏng', 'simulated') : leg.provider
    return (
      <li className="trip-leg" data-hue={hue} key={`leg-${leg.from_stop_id}-${leg.to_stop_id}`}>
        {leg.mode === 'walking' ? <Footprints size={17} aria-hidden="true" /> : <Car size={17} aria-hidden="true" />}
        <details>
          <summary>
            {leg.mode === 'walking' ? tr('Đi bộ', 'Walk') : tr('Đi xe', 'Drive')} {leg.duration_min} {tr('phút', 'min')}
            {leg.distance_m ? `, ${(leg.distance_m / 1000).toFixed(1)} km` : ''}
            {leg.provider === 'mock' ? ` (${provider})` : ''}
          </summary>
          <p>{leg.eta_source || provider}. {ageSeconds == null ? t('itinerary.routeAgeUnknown') : t('itinerary.routeAge', { age: ageSeconds })}.</p>
          {leg.eta_calculated_at && <p>{t('itinerary.routeCalculatedAt', { time: dateTimeLabel(leg.eta_calculated_at, locale) })}.</p>}
          {leg.eta_valid_until && <p className={expired ? 'is-warn' : ''}>
            {expired ? t('itinerary.routeEstimateExpired') : t('itinerary.routeValidUntil', { time: dateTimeLabel(leg.eta_valid_until, locale) })}.
          </p>}
          <p>{leg.is_realtime ? t('itinerary.liveTraffic') : t('itinerary.notLiveTraffic')}. {leg.eta_source_uri && <a href={leg.eta_source_uri} target="_blank" rel="noreferrer">{t('itinerary.routeSource')}</a>}</p>
        </details>
      </li>
    )
  }

  return (
    <div className="page-wrap trip-page">
      <div className="trip-actions">
        {onlyFreeVisits(itinerary.stops) ? (
          <p>
            {tr('Lịch này chưa có suất đặt chỗ nào nên không sửa ở đây được.', 'This trip has no bookable session, so it cannot be edited here.')}{' '}
            <Link to="/planner" className="link-btn">{tr('Lập lịch mới', 'Plan a new trip')}</Link>
            {canManageCollaboration && <> {tr('hoặc', 'or')} <a href="#collaboration-heading" className="link-btn">{tr('sửa cùng nhóm', 'edit with your group')}</a></>}.
          </p>
        ) : <>
          <Link to="/planner" state={{ editItinerary: itinerary }} className="place-back">
            <ArrowLeft size={17} aria-hidden="true" /> {t('itinerary.backToEdit')}
          </Link>
          <Link to="/chat" state={{ editItinerary: itinerary }} className="btn-line btn-sm">{tr('Sửa bằng chat', 'Adjust in chat')}</Link>
        </>}
        <button type="button" className="btn-line btn-sm" onClick={handlePrint}><Printer size={16} aria-hidden="true" /> {t('itinerary.printSave')}</button>
        <button type="button" className="btn-plate btn-sm" onClick={handleShare}>
          {copied ? <Check size={16} aria-hidden="true" /> : <Share2 size={16} aria-hidden="true" />} {copied ? t('itinerary.copied') : t('itinerary.share')}
        </button>
      </div>

      {notice && (
        <div className="inline-alert-3d" role="status">
          <span>{notice}</span>
          <button
            type="button"
            className="alert-dismiss-btn"
            onClick={() => setNotice('')}
            aria-label={t('common.close')}
          >
            <X size={14} />
          </button>
        </div>
      )}

      {/* Share Link Drawer Card */}
      {shareToken && (
        <div className="share-link-banner">
          <div className="share-link-info">
            <span className="share-link-label">{t('itinerary.publicShareUrl')}</span>
            <div className="share-input-group">
              <input
                readOnly
                value={shareUrl}
                onFocus={(event) => event.currentTarget.select()}
                className="share-url-field"
              />
              <button
                type="button"
                className="btn-primary-3d btn-sm"
                onClick={async () => {
                  await navigator.clipboard.writeText(shareUrl)
                  setCopied(true)
                  setTimeout(() => setCopied(false), 2000)
                }}
              >
                <Copy size={13} /> {copied ? t('itinerary.copiedShort') : t('itinerary.copy')}
              </button>
              <button
                type="button"
                className="btn-ghost-sm text-rose"
                onClick={async () => {
                  try {
                    await api.delete(`/itineraries/${id}/share`)
                    setShareToken('')
                    setShareUrl('')
                    setNotice(locale === 'en' ? 'Shareable link revoked.' : 'Đã thu hồi link chia sẻ.')
                  } catch {
                    setNotice(locale === 'en' ? 'Unable to revoke link.' : 'Không thể thu hồi liên kết.')
                  }
                }}
              >
                {t('itinerary.revokeShare')}
              </button>
            </div>
          </div>
        </div>
      )}


      <header className="trip-sign">
        <h1>{new Intl.DateTimeFormat(locale === 'en' ? 'en-GB' : 'vi-VN', {
          weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Asia/Ho_Chi_Minh',
        }).format(new Date(firstStart ?? itinerary.data_as_of))}</h1>
        <dl>
          {firstStart && lastStop && <div><dt>{tr('Từ', 'From')} {timeLabel(firstStart, locale)} {tr('đến', 'to')} {timeLabel(estimatedReturnAt || lastStop.end_at, locale)}</dt><dd>{Math.floor(totalMinutes / 60)}h{totalMinutes % 60 ? String(totalMinutes % 60).padStart(2, '0') : ''}</dd></div>}
          <div><dt>{tr('Điểm dừng', 'Stops')}</dt><dd>{itinerary.stops.length}</dd></div>
          <div><dt>{tr('Phút di chuyển', 'Minutes on the road')}</dt><dd>{itinerary.total_travel_min}</dd></div>
          <div><dt>{tr('Chi phí', 'Cost')}</dt><dd>{tripTotal(itinerary, locale)}</dd></div>
        </dl>
      </header>
      {(tripState || simulated) && <p className={`trip-state ${itinerary.feasibility_status === 'tentative' ? 'is-warn' : ''}`}>
        {tripState && `${tripState}.`} {simulated && <SimulatedBadge />}
      </p>}

      {/* Cancelled Slot Alerts & Replan Advice */}
      {notifications.length > 0 && (
        <section className="replan-alert-card">
          <div className="replan-header">
            <div>
              <h3>{t('itinerary.slotChangeAlert')}</h3>
              <p>{t('itinerary.slotChangeDesc')}</p>
            </div>
          </div>

          <div className="notifications-list">
            {notifications.map((item) => (
              <div key={item.event_id} className="notification-row">
                <p className="notification-msg">{item.message}</p>
                <button
                  type="button"
                  className="btn-primary-3d btn-sm"
                  onClick={() => void getAdvice(item.event_id)}
                >
                  <RefreshCw size={13} /> {t('itinerary.findAlt')}
                </button>

                {advice[item.event_id]?.proposals.map((proposal) => (
                  <article key={proposal.code} className="proposal-card-3d">
                    <div className="proposal-top">
                      <div className="proposal-badge-wrap">
                        <span className="proposal-code">
                          {t('itinerary.proposal', { code: proposal.code })}
                        </span>
                        {proposal.is_recommended && (
                          <span className="proposal-rec-tag">{t('itinerary.optimalProposal')}</span>
                        )}
                      </div>
                      <h4>{proposal.title}</h4>
                    </div>

                    <div className="proposal-stats-row">
                      {proposal.cost_diff_vnd !== null && <span className="prop-stat">
                        {t('itinerary.diffCost', {
                          cost: `${proposal.cost_diff_vnd >= 0 ? '+' : ''}${proposal.cost_diff_vnd.toLocaleString('vi-VN')}₫`,
                        })}
                      </span>}
                      <span className="prop-stat">
                        {t('itinerary.diffTravel', {
                          travel: `${proposal.travel_time_diff_min > 0 ? '+' : ''}${proposal.travel_time_diff_min} ${locale === 'en' ? 'mins' : 'phút'}`,
                        })}
                      </span>
                      <span className="prop-stat">
                        {t('itinerary.estReturn', { time: proposal.estimated_return_time })}
                      </span>
                    </div>

                    <p className="proposal-reason">{proposal.recommendation_reason_vi}</p>

                    <button
                      type="button"
                      className="btn-primary-3d btn-sm"
                      onClick={() => void acceptProposal(item.event_id, proposal)}
                    >
                      <Check size={14} /> {t('itinerary.applyProposal', { code: proposal.code })}
                    </button>
                  </article>
                ))}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Version History Diff Banner */}
      {versions.length > 1 && (
        <section className="version-diff-card">
          <div className="version-diff-header">
            <div>
              <h3>{t('itinerary.revisionHistory')}</h3>
              <p>{t('itinerary.revisionDesc')}</p>
            </div>
          </div>
          {(() => {
            const oldVersion = versions[versions.length - 2]
            const newVersion = versions[versions.length - 1]
            // Not the stop id: an accepted replan puts another experience in the same stop.
            const visit = (stop: ItineraryVersion['stops'][number]) => stop.experience_id ?? stop.poi_id
            const oldIds = oldVersion.stops.map(visit)
            const newIds = newVersion.stops.map(visit)
            const added = newVersion.stops.filter((stop) => !oldIds.includes(visit(stop)))
            const removed = oldVersion.stops.filter((stop) => !newIds.includes(visit(stop)))
            const costDiff = oldVersion.unknown_price_count || newVersion.unknown_price_count
              ? null : newVersion.total_cost_vnd - oldVersion.total_cost_vnd
            const estimated = oldVersion.cost_estimated || newVersion.cost_estimated
            const timeDiff =
              (newVersion.total_travel_time_s - oldVersion.total_travel_time_s) / 60

            return (
              <div className="version-diff-body">
                <div className="version-badges-row">
                  <span className="version-chip">
                    {t('itinerary.versionShift', { old: oldVersion.version, next: newVersion.version })}
                  </span>
                  {costDiff !== null && <span className="version-diff-stat">
                    {t('itinerary.costShift', {
                      cost: `${estimated ? tr('ước tính ', 'estimated ') : ''}${costDiff >= 0 ? '+' : ''}${costDiff.toLocaleString('vi-VN')}₫`,
                    })}
                  </span>}
                  <span className="version-diff-stat">
                    {t('itinerary.travelShift', {
                      travel: `${timeDiff >= 0 ? '+' : ''}${timeDiff} ${locale === 'en' ? 'mins' : 'phút'}`,
                    })}
                  </span>
                </div>
                {added.length > 0 && (
                  <p className="version-changes-text">
                    <strong>{t('itinerary.newAddedStops', { stops: added.map((s) => s.name).join(', ') })}</strong>
                  </p>
                )}
                {removed.length > 0 && (
                  <p className="version-changes-text">
                    <strong>{t('itinerary.omittedStops', { stops: removed.map((s) => s.name).join(', ') })}</strong>
                  </p>
                )}
              </div>
            )
          })()}
        </section>
      )}


      <div className="trip-split">
        <ol className="trip-line" aria-label={t('itinerary.timelineMain')}>
          {originLabel && <li className="trip-end"><span className="map-plate">{tr('Đi', 'Start')}</span><strong>{originLabel}</strong></li>}
          {renderLeg(legBetween(undefined, itinerary.stops[0]?.id))}
          {itinerary.stops.map((stop, index) => (
            <Fragment key={stop.id}>
              <li data-hue={categoryHue(stop.category)} className={`trip-stop ${selectedId === stop.id ? 'is-active' : ''}`}>
                <span className={`map-plate ${selectedId === stop.id ? 'is-active' : ''}`}>{stop.position}</span>
                <p className="trip-time"><time>{timeLabel(stop.start_at, locale)}</time> {tr('đến', 'to')} <time>{timeLabel(stop.end_at, locale)}</time></p>
                <h2><button type="button" aria-pressed={selectedId === stop.id} onClick={() => setSelectedId(stop.id)}>{stop.name}</button></h2>
                <p>{stop.poi.address}</p>
                <p className="trip-facts">
                  <strong>{priceText(stop, itinerary.group_size, locale)}</strong>
                  <span>{trustText(stop, locale)}</span>
                  <span>{stop.duration_min} {tr('phút tại chỗ', 'min here')}</span>
                  {stop.slot_id && <span className={stop.availability_known ? '' : 'is-warn'}>{stop.availability_known ? t('itinerary.reportedCapacity') : t('itinerary.callToConfirm')}</span>}
                </p>
                {!stop.hours_known && <p className="is-warn">{t('itinerary.hoursUnknown')}</p>}
                {(stop.taste_reasons?.length ?? 0) > 0 && <p>{reasonsText(stop.taste_reasons, locale)}</p>}
                {stop.taste_caution && <p className="is-warn">{cautionText(stop.taste_caution, locale)}</p>}
                {stop.diet_note && <p>{locale === 'vi' ? stop.diet_note : t('insight.dietNote')}</p>}
                <p className="trip-facts">
                  {stop.poi.community_rating_average != null && (stop.poi.community_rating_count ?? 0) > 0
                    ? <span><Star size={15} fill="currentColor" aria-hidden="true" /> {stop.poi.community_rating_average.toFixed(1)} ({stop.poi.community_rating_count} {tr('đánh giá', 'reviews')})</span>
                    : <span>{tr('Chưa có đánh giá từ du khách', 'No traveler ratings yet')}</span>}
                  {itinerary.completed_at && <Link to={`/places/${encodeURIComponent(stop.poi.id)}#pr-title`}>{tr('Đánh giá địa điểm này', 'Review this place')}</Link>}
                </p>
                {(stop.slot_id || (stop.ranking_reasons?.length ?? 0) > 0 || (stop.poi.source_evidence?.length ?? 0) > 0) && <details>
                  <summary>{tr('Vì sao có điểm này và nguồn dữ liệu', 'Why this stop, and its sources')}</summary>
                  {(stop.ranking_reasons?.length ?? 0) > 0 && <ul>{stop.ranking_reasons?.map((code) => <li key={code}>{getReasonCopy(code, locale)}</li>)}</ul>}
                  <div className="stop-provenance">
                      {stop.slot_id && <span className={`provenance-state provenance-${stop.data_status}`}>
                        {locale === 'en'
                          ? ({ verified: 'Source verified', stale: 'Source expired or outdated', simulated: 'Demo data', unverified: 'Not verified' } as const)[stop.data_status]
                          : ({ verified: 'Nguồn đã xác minh', stale: 'Nguồn hết hạn hoặc dữ liệu cũ', simulated: 'Dữ liệu trình diễn', unverified: 'Chưa xác minh' } as const)[stop.data_status]}
                      </span>}
                      {stop.slot_confirmed_at && (
                        <span>
                          {locale === 'en' ? 'Slot confirmed' : 'Ca xác nhận'}: {dateTimeLabel(stop.slot_confirmed_at, locale)}
                        </span>
                      )}
                      {stop.slot_expires_at && (
                        <span>
                          {locale === 'en' ? 'Slot data expires' : 'Hạn dữ liệu ca'}: {dateTimeLabel(stop.slot_expires_at, locale)}
                        </span>
                      )}
                      {([
                        [locale === 'en' ? 'Place' : 'Địa điểm', stop.poi.source_evidence ?? []],
                        [locale === 'en' ? 'Experience' : 'Trải nghiệm', stop.source_evidence ?? []],
                        [locale === 'en' ? 'Availability' : 'Khung giờ', stop.slot_source_evidence ?? []],
                      ] as const).map(([label, evidence]) => (evidence?.length ?? 0) > 0 && (
                        <div className="stop-source-group" key={label}>
                          <span>{label}:</span>
                          {evidence.map((item) => (
                            <a key={item.id} href={item.source_uri} target="_blank" rel="noreferrer">
                              {item.source_label || item.source_type}
                              {item.expires_at && `, ${locale === 'en' ? 'expires' : 'hết hạn'} ${dateTimeLabel(item.expires_at, locale)}`}
                            </a>
                          ))}
                        </div>
                      ))}
                    </div>
                </details>}
                {user?.role === 'traveler' && (() => {
                      const booking = latestBookingByStop.get(stop.id)
                      if (!booking && !stop.slot_id) return null
                      const canCancel = booking && ['pending_provider', 'awaiting_payment', 'confirmed'].includes(booking.status)
                      const canRequestAgain = !booking || ['rejected', 'cancelled', 'expired', 'refunded'].includes(booking.status)
                      return (
                        <div className={booking || stop.bookable ? 'booking-inline-panel' : 'booking-off'}>
                          {booking ? (
                            <div className="booking-inline-status">
                              <strong>{locale === 'en' ? 'Reservation' : 'Yêu cầu đặt chỗ'}: {bookingStatusLabel(booking.status, locale)}</strong>
                              <span>{booking.quantity} {locale === 'en' ? 'guest(s)' : 'khách'}, {booking.amount_vnd.toLocaleString('vi-VN')}₫</span>
                              {booking.hold_expires_at && ['pending_provider', 'awaiting_payment'].includes(booking.status) && (
                                <small>{locale === 'en' ? 'Hold expires' : 'Giữ chỗ đến'}: {dateTimeLabel(booking.hold_expires_at, locale)}</small>
                              )}
                              {booking.payment_status === 'failed' && (
                                <small>{locale === 'en' ? 'Latest payment attempt did not complete; you may retry before the hold expires.' : 'Lần thanh toán gần nhất chưa hoàn tất; bạn có thể thử lại trước khi giữ chỗ hết hạn.'}</small>
                              )}
                              {booking.cancellation_reason && <small>{booking.cancellation_reason}</small>}
                            </div>
                          ) : stop.bookable && (
                            <strong>{locale === 'en' ? 'Ask provider to confirm seats' : 'Yêu cầu cơ sở xác nhận chỗ'}</strong>
                          )}
                          {booking?.status === 'awaiting_payment' && (
                            <button type="button" className="btn-secondary-3d btn-sm" onClick={() => void checkoutBooking(booking)}>
                              {locale === 'en' ? 'Continue to payment' : 'Tiếp tục thanh toán'}
                            </button>
                          )}
                          {canCancel && booking && (
                            <button type="button" className="btn-secondary-3d btn-sm" disabled={bookingBusyStopId === stop.id} onClick={() => void cancelReservation(booking)}>
                              {locale === 'en' ? 'Request cancellation' : 'Yêu cầu hủy'}
                            </button>
                          )}
                          {canRequestAgain && stop.bookable && (
                            <div className="booking-inline-controls">
                              <label>
                                {locale === 'en' ? 'Guests' : 'Số khách'}
                                <input type="number" min={1} max={itinerary.group_size ?? 50} value={bookingQuantity} onChange={(event) => setBookingQuantity(Math.max(1, Math.min(itinerary.group_size ?? 50, Number(event.target.value) || 1)))} />
                              </label>
                              <button type="button" className="btn-primary-3d btn-sm" disabled={bookingBusyStopId === stop.id} onClick={() => void holdStop(stop.id)}>
                                {bookingBusyStopId === stop.id
                                  ? (locale === 'en' ? 'Sending…' : 'Đang gửi…')
                                  : (locale === 'en' ? 'Request temporary hold' : 'Yêu cầu giữ chỗ tạm thời')}
                              </button>
                            </div>
                          )}
                          {canRequestAgain && stop.bookable && (
                            <small>{tr('Giá trong lịch là giá lúc lưu. Số tiền theo giá hôm nay sẽ hiện ở đây sau khi gửi yêu cầu, trước khi bạn thanh toán.', 'The price in this trip is from when it was saved. The amount at today\'s price appears here after you send the request, before you pay.')}</small>
                          )}
                          {canRequestAgain && stop.bookable && (
                            <small>{locale === 'en' ? 'The app holds seats for 15 minutes while the provider responds; this is not confirmed until they accept.' : 'Ứng dụng giữ chỗ tạm 15 phút trong khi chờ cơ sở phản hồi; chưa xác nhận cho tới khi cơ sở chấp nhận.'}</small>
                          )}
                          {canRequestAgain && !stop.bookable && (
                            <small>{locale === 'en' ? 'Booking is disabled for demo or unverified catalog data.' : 'Chưa thể đặt chỗ với dữ liệu trình diễn hoặc chưa được xác minh.'}</small>
                          )}
                          {(booking || stop.bookable) && (booking?.amount_vnd || stop.cost_vnd || 0) > 0 && (
                            <small>{locale === 'en' ? 'Checkout redirects to the configured payment provider. The reservation is confirmed only after the server verifies its payment notification.' : 'Thanh toán sẽ chuyển đến cổng đã cấu hình. Đặt chỗ chỉ được xác nhận sau khi máy chủ xác minh thông báo thanh toán.'}</small>
                          )}
                        </div>
                      )
                    })()}
              </li>
              {renderLeg(legBetween(stop.id, itinerary.stops[index + 1]?.id), categoryHue(stop.category))}
            </Fragment>
          ))}
          {destinationLabel && <li className="trip-end"><span className="map-plate">{tr('Về', 'End')}</span><strong>{destinationLabel}</strong></li>}
        </ol>

        <section className="trip-map" aria-label={tr('Bản đồ lộ trình', 'Route map')}>
          <MapAdapter
            points={points}
            routes={mapRoutes}
            selectedId={selectedId}
            onSelect={setSelectedId}
            pointSourceLabel={tr('Địa điểm trong lịch trình', 'Itinerary location')}
            mapFooterLabel={itinerary.routes?.some((leg) => leg.provider === 'mock') ? (locale === 'en' ? 'Demo straight-line routes; not navigation instructions' : 'Tuyến đường thẳng mô phỏng; không dùng để chỉ đường thực tế') : (locale === 'en' ? 'Trip endpoints, stops, and provider route geometry' : 'Điểm đầu-cuối, điểm dừng và hình học tuyến từ nhà cung cấp')}
          />
          <p className="trip-map-note">
            {itinerary.routes?.some((leg) => leg.provider === 'mock') ? (locale === 'en' ? 'Simulated routes and ETA for testing the itinerary flow.' : 'Tuyến và thời gian di chuyển mô phỏng để thử luồng lập lịch.') : t('itinerary.routeMatrixNote')}
            {itinerary.routes?.some((leg) => leg.provider === 'valhalla_pedestrian') && <>{' '}<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">Valhalla, © OpenStreetMap contributors</a></>}
          </p>
        </section>
      </div>

      <section className="trip-why">
        <h2>{t('itinerary.whyProposed')}</h2>
        <ul>{itinerary.explanation.reason_codes.map((code) => <li key={code}>{getReasonCopy(code, locale)}</li>)}</ul>
        <div className="trip-sky">
          <section>
            <strong>{itinerary.explanation.weather_forecast ? tr('Thời tiết ngày đi', 'Weather for this trip') : tr('Chưa có dự báo thời tiết', 'Weather forecast unavailable')}</strong>
            {itinerary.explanation.weather_forecast ? <>
              <p>
                {itinerary.explanation.weather_forecast.forecast_date}: {tr('khả năng mưa', 'rain chance')} {itinerary.explanation.weather_forecast.precipitation_probability_pct}%,{' '}
                {itinerary.explanation.weather_forecast.precipitation_sum_mm.toLocaleString(locale === 'en' ? 'en-US' : 'vi-VN')} mm
              </p>
              <p>{tr('Đây là dự báo, không phải cam kết. Cập nhật', 'A forecast, not a guarantee. Updated')} {dateTimeLabel(itinerary.explanation.weather_forecast.retrieved_at, locale)}. <a href={itinerary.explanation.weather_forecast.source_url} target="_blank" rel="noreferrer">{itinerary.explanation.weather_forecast.source}</a></p>
            </> : <p>{getReasonCopy('WEATHER_FORECAST_UNAVAILABLE', locale)}</p>}
          </section>
          {itinerary.explanation.flood_risk && (
            <section aria-label={locale === 'en' ? 'Flood status' : 'Tình trạng ngập'}>
              <strong>{locale === 'en' ? 'Flood status: unknown' : 'Tình trạng ngập: chưa rõ'}</strong>
              <p>
                {locale === 'en' ? itinerary.explanation.flood_risk.message_en : itinerary.explanation.flood_risk.message_vi}
              </p>
              <p>{locale === 'en' ? 'Rain forecast is not used as a flood observation; no route-segment flood probability was calculated.' : 'Dự báo mưa không được xem là báo cáo ngập; chưa tính xác suất ngập cho từng đoạn đường.'}</p>
              {!itinerary.explanation.flood_risk.model_available && (
                <p>{locale === 'en' ? 'A verified flood model is not available for operational use.' : 'Chưa có mô hình ngập đủ xác minh để dùng vận hành.'}</p>
              )}
            </section>
          )}
        </div>
        {itinerary.explanation.ranking_source === 'bootstrap_ml_model' && (
          <div className="lost-intents-notice" role="note">
            <AlertCircle size={15} />
            <span>{locale === 'en'
              ? 'Experimental ranking only: labels are weak/rule-generated and operational data is not verified. Feasibility checks remain authoritative.'
              : 'Chỉ là xếp hạng thử nghiệm: nhãn được tạo yếu theo quy tắc và dữ liệu vận hành chưa được xác minh. Các kiểm tra khả thi vẫn là căn cứ quyết định.'}</span>
          </div>
        )}
        {itinerary.explanation.lost_intents.length > 0 && (
          <div className="lost-intents-notice"><AlertCircle size={17} aria-hidden="true" /><span>{t('itinerary.lostIntents', { lost: itinerary.explanation.lost_intents.map(interestName).join(', ') })}</span></div>
        )}
        {itinerary.explanation.ranking_source && (
          <p className="trip-model">
            {tr('Nguồn xếp hạng:', 'Ranking source:')}{' '}
            {itinerary.explanation.ranking_source === 'rule_baseline'
              ? 'rule-baseline-v1'
              : itinerary.explanation.ranking_source === 'bootstrap_ml_model'
                ? `${itinerary.explanation.ranking_model_version || 'bootstrap ranker'} (${tr('thử nghiệm', 'experimental')})`
                : itinerary.explanation.ranking_model_version || 'ML ranker'}
          </p>
        )}
        <p>{t('itinerary.tryAnotherQuestion')} <Link to="/planner">{t('itinerary.tryAnotherBtn')}</Link></p>
      </section>

      {canManageCollaboration && (
        <CollaborationPanel
          itinerary={itinerary}
          currentVersion={collaborationVersion}
          proposals={collaborationProposals}
          inviteActive={inviteActive}
          inviteUrl={collaborationInviteUrl}
          connectionState={ownerCollaborationSocket.state}
          presenceCount={presenceCount}
          onCreateInvite={handleCreateCollaborationInvite}
          onRevokeInvite={handleRevokeCollaborationInvite}
          onReview={handleReviewCollaborationProposal}
        />
      )}

      {user?.role === 'traveler' && !itinerary.completed_at && (
        <section className="feedback-section-card" aria-label={locale === 'en' ? 'Complete trip' : 'Hoàn tất chuyến đi'}>
          <div className="feedback-header">
            <div>
              <h3>{locale === 'en' ? 'Confirm that you completed this trip' : 'Xác nhận chuyến đi đã hoàn tất'}</h3>
              <p>{locale === 'en' ? 'This itinerary is already saved in your history. After the last scheduled place, mark it complete to unlock a rating for each visited place.' : 'Lịch trình đã được lưu tự động trong lịch sử. Sau khi kết thúc địa điểm cuối cùng, đánh dấu hoàn tất để mở đánh giá từng nơi đã ghé.'}</p>
            </div>
          </div>
          <button type="button" className="btn-primary-3d btn-sm" disabled={!canCompleteTrip || completionBusy} onClick={() => void handleCompleteItinerary()}>
            {completionBusy ? (locale === 'en' ? 'Saving…' : 'Đang lưu…') : (locale === 'en' ? 'Mark trip complete' : 'Đánh dấu chuyến đi hoàn tất')}
          </button>
          {!canCompleteTrip && <p className="mt-2 text-sm text-slate-400">{locale === 'en' ? 'Available after the last scheduled stop ends.' : 'Nút sẽ mở khi khung giờ địa điểm cuối cùng kết thúc.'}</p>}
        </section>
      )}

      {/* Post-trip Review Section */}
      {(user?.role !== 'traveler' || itinerary.completed_at) && <div className="feedback-section-card">
        <div className="feedback-header">
          <div>
            <h3>{t('itinerary.postTripReview')}</h3>
            <p>{t('itinerary.postTripSub')}</p>
          </div>
        </div>

        {user?.role === 'traveler' && itinerary.completed_at ? (
          <form onSubmit={handleFeedback} className="feedback-form-layout">
            <div className="feedback-rating-row">
              <span className="rating-label">{t('itinerary.satisfactionLevel')}</span>
              <div className="star-rating-buttons">
                {[1, 2, 3, 4, 5].map((star) => (
                  <button
                    key={star}
                    type="button"
                    className={`star-btn ${rating >= star ? 'star-active' : ''}`}
                    onClick={() => setRating(star)}
                    aria-label={`${star} star`}
                  >
                    <Star
                      size={20}
                      className={rating >= star ? 'is-on' : ''}
                    />
                  </button>
                ))}
                <span className="rating-score-text">
                  {rating === 5
                    ? t('itinerary.rate5')
                    : rating === 4
                    ? t('itinerary.rate4')
                    : rating === 3
                    ? t('itinerary.rate3')
                    : t('itinerary.rateLow')}
                </span>
              </div>
            </div>

            <div className="field-group-3d">
              <span>{t('itinerary.detailedFeedback')}</span>
              <textarea
                required
                minLength={1}
                maxLength={4000}
                rows={3}
                value={reviewText}
                onChange={(e) => setReviewText(e.target.value)}
                placeholder={t('itinerary.feedbackPlaceholder')}
                className="feedback-textarea"
              />
            </div>

            <button type="submit" className="btn-primary-3d">
              <span>{t('itinerary.submitFeedback')}</span>
              <ArrowRight size={16} />
            </button>
          </form>
        ) : (
          <div className="feedback-guest-notice">
            <p>
              {t('itinerary.loginToReview')}
            </p>
            <Link to="/login" className="btn-secondary-3d btn-sm">
              {t('itinerary.loginNow')}
            </Link>
          </div>
        )}
      </div>}

      {activeStop && (
        <div className="sr-only" aria-live="polite">
          {locale === 'en' ? `Viewing ${activeStop.name} on map` : `Đang xem ${activeStop.name} trên bản đồ`}
        </div>
      )}
    </div>
  )
}
