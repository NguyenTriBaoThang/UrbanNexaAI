import { areaLabel } from '../categories'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Composer, Working } from '../components/agent/Composer'
import { useVoice } from '../components/agent/useVoice'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { resolveClassSlot } from '../components/trip/plannerTransfer'
import { api, apiErrorMessage, confirmItinerary, getExperiences, getRoutingCapabilities, previewItinerary, sendChatMessage } from '../api/client'
import type { ChatConstraints, Itinerary, PlanPreview, PlanRequest, POI, RoutingCapabilities } from '../types'
import { chatWeights, chosenWeights, sentWeights, savedTripIntro } from '../components/trip/plannerTransfer'
import { priceText, tripTotal } from '../components/trip/stopFacts'
import { useTranslation } from '../i18n'
import { useJourney, useTripField, useAssistantField, chatContext } from '../journey'
import { tagLabel } from '../tags'
import { MapAdapter, type MapPoint, type MapRoute } from '../components/map/MapAdapter'

type ChatLine = {
  id: string
  role: 'assistant' | 'user'
  text: string
  time?: string
  snapshot?: Partial<ChatConstraints>
  assistantMode?: 'openai_compatible' | 'local_fallback' | 'gemini_compatible' | 'qwen_compatible' | 'unavailable'
}

const localDate = (date: Date) =>
  new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' }).format(date)

function formatTimeOnly(date: Date, locale: string) {
  return new Intl.DateTimeFormat(locale === 'vi' ? 'vi-VN' : 'en-US', {
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function makeConversationId() {
  return globalThis.crypto?.randomUUID?.() ?? `chat-${Date.now()}`
}

function foldPlaceName(value: string) {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .toLocaleLowerCase('vi-VN')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

function findMatchingPoi(name: string, pois: POI[]) {
  const needle = foldPlaceName(name)
  if (needle.length < 3) return undefined
  return pois.find((poi) => {
    const candidate = foldPlaceName(poi.name)
    return candidate === needle || (needle.length >= 5 && (candidate.includes(needle) || needle.includes(candidate)))
  })
}

function formatMoney(value: number) {
  return `${new Intl.NumberFormat('vi-VN').format(value)} ₫`
}

function getChatError(reason: unknown, locale: 'vi' | 'en') {
  if (typeof reason === 'object' && reason !== null && 'response' in reason) {
    const response = (reason as { response?: unknown }).response
    if (response) return apiErrorMessage(reason, locale)
  }
  if (reason instanceof Error && reason.message && reason.message !== 'Network Error') return reason.message
  if (locale === 'en') return 'Could not connect to the API. Check that the server is running and try again.'
  return 'Không kết nối được API. Kiểm tra máy chủ rồi thử lại.'
}

/** Formats simple markdown bold (**text**) and line breaks into JSX */
function FormattedChatMessage({ content }: { content: string }) {
  const lines = content.split('\n')
  return (
    <div className="chat-rich-text">
      {lines.map((line, lIdx) => {
        const trimmed = line.trim()
        const isBullet = trimmed.startsWith('- ') || trimmed.startsWith('• ')
        const text = isBullet ? trimmed.replace(/^[-•]\s*/, '') : line

        // Parse bold segments
        const parts = text.split(/(\*\*[^*]+\*\*)/g)
        const rendered = parts.map((part, pIdx) => {
          if (part.startsWith('**') && part.endsWith('**')) {
            return <strong key={pIdx}>{part.slice(2, -2)}</strong>
          }
          return part
        })

        if (isBullet) {
          return (
            <div key={lIdx} className="chat-bullet-row">
              <span className="chat-bullet-dot" />
              <span>{rendered}</span>
            </div>
          )
        }

        return (
          <p key={lIdx} className={line === '' ? 'chat-p-blank' : 'chat-p'}>
            {rendered}
          </p>
        )
      })}
    </div>
  )
}

export function ChatPage() {
  const { t, locale } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const { trip, setTrip, applyConstraints } = useJourney()

  const initialMessage = useMemo<ChatLine>(() => ({
    id: 'welcome',
    role: 'assistant',
    text: t('chat.welcome'),
    time: t('chat.justNow'),
  }), [t])

  const [conversationId, setConversationId] = useAssistantField('conversationId')
  const [messages, setMessages] = useAssistantField('messages')
  const userTurns = messages.filter((message) => message.role === 'user').map((message) => message.text)
  const [planningTurns, setPlanningTurns] = useState<string[]>([])
  const [storedConstraints, setConstraints] = useAssistantField('constraints')
  const constraints = chatContext(trip, storedConstraints)
  const [busy, setBusy] = useAssistantField('busy')
  // Place and experience pages link here with ?q=<question> to start the conversation about that place.
  const [searchParams] = useSearchParams()
  const [draft, setDraft] = useState(() => (searchParams.get('q') ?? '').slice(0, 500))
  const [creating, setCreating] = useState(false)
  const [savingPreview, setSavingPreview] = useState(false)
  const [error, setError] = useState('')
  const [pois, setPois] = useState<POI[]>([])
  const [poiError, setPoiError] = useState('')
  const [routingCapabilities, setRoutingCapabilities] = useState<RoutingCapabilities | null>(null)
  const [date, setDate] = useTripField('date')
  const [originId, setOriginId] = useTripField('originId')
  const [destinationId, setDestinationId] = useTripField('destinationId')
  const [, setJourneyLockedPois] = useTripField('lockedPois')
  const [lockedOverrides, setLockedOverrides] = useState<Record<number, string>>({})
  const [planPreview, setPlanPreview] = useState<PlanPreview | null>(null)
  const [previewRequest, setPreviewRequest] = useState<PlanRequest | null>(null)
  const [previewSelectedId, setPreviewSelectedId] = useState('')
  const feedContainerRef = useRef<HTMLDivElement>(null)
  const previewRef = useRef<HTMLElement>(null)
  const [isAtBottom, setIsAtBottom] = useState(true)
  const editSource = (location.state as { editItinerary?: Itinerary } | null)?.editItinerary
  const appliedEditId = useRef('')

  useEffect(() => {
    if (!editSource || !pois.length || appliedEditId.current === editSource.itinerary_id) return
    appliedEditId.current = editSource.itinerary_id
    const localDateTime = (value: string) => new Date(value)
    const startValue = editSource.start_at || editSource.stops[0]?.start_at
    if (startValue) {
      setDate(localDate(localDateTime(startValue)))
    }
    const localTime = (value: string | undefined) => value ? new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }).format(new Date(value)) : null
    const sourceDate = startValue ? localDate(localDateTime(startValue)) : date
    const intentWeights = chosenWeights(
      chatWeights(Object.entries(editSource.intent_weights ?? {}).filter(([, weight]) => weight > 0).map(([interest]) => interest)) ?? {})
    const transportMode: ChatConstraints['travel_mode'] = editSource.transport_mode === 'driving'
      ? 'car'
      : editSource.transport_mode === 'bicycling' ? 'motorcycle'
        : editSource.transport_mode || 'motorcycle'
    const editConstraints: ChatConstraints = {
      trip_date: sourceDate,
      group_size: editSource.group_size ?? trip.groupSize,
      start_time: localTime(editSource.start_at || editSource.stops[0]?.start_at) || trip.startTime,
      return_deadline: localTime(editSource.return_deadline) || trip.endTime,
      budget_vnd: editSource.budget_vnd ?? trip.budget,
      travel_mode: transportMode,
      travel_mode_confirmed: true,
      intent_weights: intentWeights,
      locked_pois: editSource.stops.map((stop) => stop.poi.name),
      is_complete: true,
      missing_fields: [],
      clarification_question_vi: null,
    }
    applyConstraints(editConstraints)
    setJourneyLockedPois(editSource.stops.map((stop) => stop.poi.id))
    const closestPoi = (latitude: number | null | undefined, longitude: number | null | undefined, label: string | null | undefined) => {
      const byName = findMatchingPoi(label || '', pois)
      if (byName) return byName.id
      if (latitude == null || longitude == null) return ''
      const nearest = [...pois].sort((a, b) =>
        Math.hypot(a.latitude - latitude, a.longitude - longitude) - Math.hypot(b.latitude - latitude, b.longitude - longitude),
      )[0]
      return nearest && Math.hypot(nearest.latitude - latitude, nearest.longitude - longitude) <= 0.005 ? nearest.id : ''
    }
    setOriginId(closestPoi(editSource.origin_latitude, editSource.origin_longitude, editSource.origin_label))
    setDestinationId(closestPoi(editSource.destination_latitude, editSource.destination_longitude, editSource.destination_label))
    setLockedOverrides(Object.fromEntries(editSource.stops.map((stop, index) => [index, stop.poi.id])))
    setConversationId(makeConversationId())
    setPlanningTurns([locale === 'en' ? 'I want to adjust this saved itinerary.' : 'Tôi muốn điều chỉnh lịch trình đã lưu này.'])
    setMessages([
      { id: 'edit-request', role: 'user', text: locale === 'en' ? 'I want to adjust this saved itinerary.' : 'Tôi muốn điều chỉnh lịch trình đã lưu này.', time: t('chat.justNow') },
      {
        id: 'edit-context', role: 'assistant', time: t('chat.justNow'),
        text: savedTripIntro(editSource, Object.keys(intentWeights).length > 0, locale),
      },
    ])
    setDraft('')
    setError('')
    setPlanPreview(null)
    setPreviewRequest(null)
  }, [applyConstraints, date, editSource, locale, pois, setConversationId, setDate, setDestinationId, setDraft, setError, setJourneyLockedPois, setMessages, setOriginId, setPlanningTurns, setPreviewRequest, setPlanPreview, setLockedOverrides, t, trip.budget, trip.endTime, trip.groupSize, trip.startTime])

  // On narrow screens the preview sits below the conversation, so bring it into view once.
  const hasPreview = planPreview != null
  useEffect(() => { if (hasPreview) previewRef.current?.scrollIntoView({ block: 'nearest' }) }, [hasPreview])

  const handleFeedScroll = () => {
    const el = feedContainerRef.current
    if (!el) return
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    setIsAtBottom(distanceFromBottom < 75)
  }

  // Update initial message on locale change if conversation has not started
  useEffect(() => {
    if (userTurns.length === 0) {
      setMessages([{
        id: 'welcome',
        role: 'assistant',
        text: t('chat.welcome'),
        time: t('chat.justNow'),
      }])
    }
  }, [locale, userTurns.length, t])

  useEffect(() => {
    let active = true
    api.get<POI[]>('/pois')
      .then(({ data }) => { if (active) setPois(data) })
      .catch((reason: unknown) => { if (active) setPoiError(getChatError(reason, locale)) })
    return () => { active = false }
  }, [locale])

  useEffect(() => {
    let active = true
    void getRoutingCapabilities()
      .then((capabilities) => { if (active) setRoutingCapabilities(capabilities) })
      .catch(() => { if (active) setRoutingCapabilities(null) })
    return () => { active = false }
  }, [])

  // Auto-scroll inside feed container only when user is near bottom or messages change
  useEffect(() => {
    if (isAtBottom && feedContainerRef.current) {
      feedContainerRef.current.scrollTo({
        top: feedContainerRef.current.scrollHeight,
      })
    }
  }, [messages, busy, isAtBottom])

  const lockedPlaces = useMemo(() => (constraints?.locked_pois ?? []).map((name, index) => ({
    name,
    poiId: lockedOverrides[index] !== undefined
      ? lockedOverrides[index]
      : findMatchingPoi(name, pois)?.id ?? '',
  })), [constraints, lockedOverrides, pois])

  const unresolvedLockedPlaces = lockedPlaces.filter((place) => !place.poiId)
  const plannerTravelMode = constraints?.travel_mode === 'car' ? 'car' : constraints?.travel_mode
  const unsupportedTravelMode = Boolean(
    routingCapabilities && plannerTravelMode && !routingCapabilities.supported_modes.includes(plannerTravelMode),
  )
  const routingUnavailable = routingCapabilities?.configured === false
  const routeInputsReady = Boolean(
    date && originId && destinationId && constraints?.travel_mode_confirmed &&
    routingCapabilities?.configured && !poiError && unresolvedLockedPlaces.length === 0 &&
    !unsupportedTravelMode && !routingUnavailable,
  )
  const canPreviewItinerary = Boolean(constraints?.is_complete && routeInputsReady && !busy && !creating)
  const canSavePreview = Boolean(planPreview && previewRequest && !busy && !creating)

  const previewMapPoints = useMemo<MapPoint[]>(() => {
    if (!planPreview) return []
    const points: MapPoint[] = []
    if (planPreview.origin_latitude != null && planPreview.origin_longitude != null) {
      points.push({
        id: 'preview-origin',
        latitude: planPreview.origin_latitude,
        longitude: planPreview.origin_longitude,
        name: planPreview.origin_label || (locale === 'en' ? 'Trip origin' : 'Điểm xuất phát'),
        category: locale === 'en' ? 'Origin' : 'Điểm đi',
        type: 'origin',
      })
    }
    for (const stop of planPreview.stops) {
      points.push({
        id: stop.id,
        placeId: stop.poi.id,
        latitude: stop.poi.latitude,
        longitude: stop.poi.longitude,
        name: stop.poi.name || stop.name,
        category: stop.category,
        number: stop.position,
        time: formatTimeOnly(new Date(stop.start_at), locale),
        type: 'stop',
        address: stop.poi.address,
      })
    }
    if (planPreview.destination_latitude != null && planPreview.destination_longitude != null) {
      points.push({
        id: 'preview-destination',
        latitude: planPreview.destination_latitude,
        longitude: planPreview.destination_longitude,
        name: planPreview.destination_label || (locale === 'en' ? 'Return point' : 'Điểm quay về'),
        category: locale === 'en' ? 'Destination' : 'Điểm về',
        type: 'destination',
      })
    }
    return points
  }, [planPreview, locale])

  const previewMapRoutes = useMemo<MapRoute[]>(() => (planPreview?.routes ?? [])
    .filter((route) => route.geometry && route.geometry.length > 1)
    .map((route, index) => ({
      id: `${route.from_stop_id ?? 'origin'}-${route.to_stop_id ?? 'destination'}-${index}`,
      coordinates: route.geometry!,
      fromName: route.from_label ?? undefined,
      toName: route.to_label ?? undefined,
      legIndex: index + 1,
      durationMin: route.duration_min,
      distanceM: route.distance_m,
    })), [planPreview])

  const criteriaStatus = useMemo(() => {
    const hasGroup = Boolean(constraints?.group_size)
    const hasTime = Boolean(constraints?.start_time && constraints?.return_deadline)
    const hasBudget = Boolean(constraints?.budget_vnd)
    const hasIntents = Boolean(
      constraints?.intent_weights &&
      Object.values(constraints.intent_weights).some((w) => w > 0)
    )

    const totalCriteria = 4
    let metCriteria = 0
    if (hasGroup) metCriteria++
    if (hasTime) metCriteria++
    if (hasBudget) metCriteria++
    if (hasIntents) metCriteria++

    const percentage = Math.round((metCriteria / totalCriteria) * 100)
    return {
      hasGroup,
      hasTime,
      hasBudget,
      hasIntents,
      percentage,
      metCriteria,
      totalCriteria,
    }
  }, [constraints])

  // Contextual smart quick reply chips
  const quickSuggestions = useMemo(() => {
    const list: { label: string; text: string }[] = []
    if (!criteriaStatus.hasGroup) {
      list.push({ label: locale === 'en' ? '2 people' : '2 người', text: locale === 'en' ? 'Our group has 2 people.' : 'Nhóm mình đi 2 người.' })
      list.push({ label: locale === 'en' ? '4 people' : '4 người', text: locale === 'en' ? 'Our group has 4 people.' : 'Nhóm mình đi 4 người.' })
    }
    if (!criteriaStatus.hasTime) {
      list.push({ label: '08:30 - 17:30', text: locale === 'en' ? 'We want to travel from 08:30 to 17:30.' : 'Tụi mình muốn đi từ 08:30 đến 17:30.' })
      list.push({ label: '14:00 - 21:30', text: locale === 'en' ? 'We want to travel from 14:00 to 21:30.' : 'Tụi mình muốn đi từ 14:00 đến 21:30.' })
    }
    if (!criteriaStatus.hasBudget) {
      list.push({ label: locale === 'en' ? '500k per person' : '500 nghìn mỗi người', text: locale === 'en' ? 'Budget is around 500,000 VND per person.' : 'Ngân sách khoảng 500.000₫ mỗi người.' })
      list.push({ label: locale === 'en' ? '1.2 million in total' : 'Tổng 1,2 triệu', text: locale === 'en' ? 'Total group budget is 1,200,000 VND.' : 'Tổng ngân sách của nhóm là 1.200.000₫.' })
    }
    if (!constraints?.travel_mode_confirmed || unsupportedTravelMode) {
      list.push({ label: locale === 'en' ? 'Motorbike' : 'Xe máy', text: locale === 'en' ? 'We will travel by motorbike.' : 'Phương tiện di chuyển bằng xe máy.' })
      list.push({ label: locale === 'en' ? 'Car or taxi' : 'Ô tô hoặc taxi', text: locale === 'en' ? 'We will travel by car or taxi.' : 'Phương tiện di chuyển bằng ô tô hoặc taxi.' })
    }
    if (!criteriaStatus.hasIntents) {
      list.push({ label: locale === 'en' ? 'Food and coffee' : 'Ăn uống, cà phê', text: locale === 'en' ? 'We want to focus on authentic street food and specialty cafes.' : 'Mình muốn ưu tiên ăn uống đặc sản và cà phê.' })
      list.push({ label: locale === 'en' ? 'Crafts and pottery' : 'Thủ công, làm gốm', text: locale === 'en' ? 'We love hands-on pottery workshops and craft studios.' : 'Mình thích làm gốm và các xưởng thủ công.' })
    }
    return list.slice(0, 5)
  }, [criteriaStatus, constraints?.travel_mode_confirmed, locale, unsupportedTravelMode])

  const intentLabels: Record<string, string> = {
    'thủ_công': t('home.catCraft'), 'ẩm_thực': t('home.catFood'), 'văn_hóa': t('home.catCulture'), 'thư_giãn': t('home.catNature'),
  }

  async function submitMessage() {
    const text = draft.trim()
    if (!text || busy || creating) return

    const nextTurns = [...userTurns, text]
    if (nextTurns.reduce((total, turn) => total + turn.length, 0) > 3900) {
      setError(locale === 'en'
        ? 'Conversation is very long. Please start a new chat to prevent dropping earlier constraints.'
        : 'Cuộc trò chuyện đã dài. Hãy bắt đầu cuộc trò chuyện mới để tránh bỏ sót ràng buộc cũ.')
      return
    }

    const nowStr = formatTimeOnly(new Date(), locale)
    setDraft('')
    setError('')
    setMessages((current) => [...current, { id: `user-${Date.now()}`, role: 'user', text, time: nowStr }])
    setBusy(true)

    try {
      const selectedDestination = pois.find((poi) => poi.id === destinationId)
      const result = await sendChatMessage({
        message: text,
        language: locale,
        prior_user_messages: planningTurns.slice(-30),
        conversation_id: conversationId,
        model_id: trip.modelId || undefined,
        trip_context: {
          trip_date: date || null,
          has_planning_context: Boolean(constraints),
          planner_constraints: constraints && { ...constraints, intent_weights: sentWeights(constraints.intent_weights) },
          destination: selectedDestination
            ? { name: selectedDestination.name, latitude: selectedDestination.latitude, longitude: selectedDestination.longitude }
            : null,
        },
      })
      if (result.intent === 'planning') {
        setPlanningTurns((current) => [...current, text])
      }
      const planningConstraints = result.intent === 'planning' && result.structured_constraints
        ? { ...result.structured_constraints, intent_weights: chosenWeights(result.structured_constraints.intent_weights) } : null
      const effectiveDate = planningConstraints?.trip_date || date
      if (planningConstraints) {
        applyConstraints(planningConstraints)
        setLockedOverrides({})
        if (planningConstraints.trip_date) setDate(planningConstraints.trip_date)
        setPlanPreview(null)
        setPreviewRequest(null)
      }
      const missingRouteInputs = planningConstraints ? [
        !effectiveDate ? (locale === 'en' ? 'trip date' : 'ngày đi') : '',
        !originId ? (locale === 'en' ? 'starting point' : 'điểm xuất phát') : '',
        !destinationId ? (locale === 'en' ? 'return point' : 'điểm quay về') : '',
        !planningConstraints.travel_mode_confirmed ? (locale === 'en' ? 'travel mode' : 'phương tiện di chuyển') : '',
      ].filter(Boolean) : []
      const routeInstructions = planningConstraints ? [
        !effectiveDate ? (locale === 'en' ? 'Choose the trip date in the Route panel.' : 'Chọn ngày đi trong khung Tuyến đường.') : '',
        !originId ? (locale === 'en' ? 'Choose a starting point there.' : 'Chọn điểm xuất phát tại đó.') : '',
        !destinationId ? (locale === 'en' ? 'Choose a return point there.' : 'Chọn điểm quay về tại đó.') : '',
        !planningConstraints.travel_mode_confirmed ? (locale === 'en' ? 'Tell me your travel mode here.' : 'Nhắn phương tiện bạn sẽ dùng tại đây.') : '',
      ].filter(Boolean) : []
      const routeQuestion = missingRouteInputs.length
        ? (locale === 'en'
          ? `To choose a suitable route, please provide ${missingRouteInputs.join(', ')}. ${routeInstructions.join(' ')}`
          : `Để chọn tuyến đường phù hợp, bạn bổ sung giúp mình ${missingRouteInputs.join(', ')} nhé. ${routeInstructions.join(' ')}`)
        : ''
      const assistantText = [result.reply || t('chat.constraintsDesc'), routeQuestion].filter(Boolean).join('\n\n')
      setMessages((current) => [
        ...current,
        {
          id: `assistant-${Date.now()}`,
          role: 'assistant',
          text: assistantText,
          time: formatTimeOnly(new Date(), locale),
          snapshot: planningConstraints ?? undefined,
          assistantMode: result.assistant_mode,
        },
      ])
    } catch (reason) {
      setError(getChatError(reason, locale))
      setMessages((current) => [
        ...current,
        {
          id: `error-${Date.now()}`,
          role: 'assistant',
          text: locale === 'en'
            ? 'I could not reach the assistant. Please try again in a moment.'
            : 'Mình chưa kết nối được trợ lý. Bạn thử lại sau ít phút nhé.',
          time: formatTimeOnly(new Date(), locale),
        },
      ])
    } finally {
      setBusy(false)
    }
  }

  function startNewConversation() {
    voice.stop()
    setTrip(current => ({ ...current, fixedVisit: null, concierge: null, lockedPois: [], selected: [] }))
    setConversationId(makeConversationId())
    setMessages([initialMessage])
    setPlanningTurns([])
    setConstraints(null)
    setDraft('')
    setError('')
    setLockedOverrides({})
    setDate('')
    setOriginId('')
    setDestinationId('')
    setPlanPreview(null)
    setPreviewRequest(null)
  }

  function applySuggestion(suggestionText: string) {
    setDraft(suggestionText)
    const textarea = document.getElementById('chat-message') as HTMLTextAreaElement | null
    textarea?.focus()
  }

  function invalidatePreview() {
    setPlanPreview(null)
    setPreviewRequest(null)
  }

  async function buildPlanRequest(): Promise<PlanRequest> {
    if (!constraints?.is_complete || !date || !originId || !destinationId || !constraints.travel_mode_confirmed || unresolvedLockedPlaces.length) {
      throw new Error(locale === 'en'
        ? 'Please complete the trip details, choose a date and both route points, and tell me your travel mode.'
        : 'Bạn hãy bổ sung ràng buộc chuyến đi, chọn ngày và hai điểm tuyến đường, đồng thời cho biết phương tiện.')
    }
      const startAt = new Date(`${date}T${constraints.start_time}:00+07:00`)
      const returnAt = new Date(`${date}T${constraints.return_deadline}:00+07:00`)
      if (startAt.getTime() <= Date.now()) {
        throw new Error(locale === 'en'
          ? 'Start time has passed. Please select a future date or adjust the start time.'
          : 'Giờ bắt đầu đã qua. Hãy chọn ngày đi khác hoặc điều chỉnh giờ bắt đầu.')
      }
      if (returnAt <= startAt) {
        throw new Error(locale === 'en'
          ? 'Return time must be after start time on the same date.'
          : 'Giờ về phải sau giờ bắt đầu trong cùng ngày. Hãy điều chỉnh giờ trong cuộc trò chuyện.')
      }

      const origin = pois.find((poi) => poi.id === originId)
      const destination = pois.find((poi) => poi.id === destinationId)
      if (!origin || !destination) {
        throw new Error(locale === 'en'
          ? 'Departure or destination landmark not found in catalog.'
          : 'Không tìm thấy điểm xuất phát hoặc điểm về trong danh mục.')
      }
      if (routingCapabilities && !routingCapabilities.supported_modes.includes(constraints.travel_mode)) {
        throw new Error(locale === 'en'
          ? 'Directions are not available for this way of travelling. Choose motorbike, walking or car in the chat.'
          : 'Chưa chỉ đường được cho phương tiện này. Hãy nhắn lại để chọn xe máy, đi bộ hoặc ô tô.')
      }
      if (routingUnavailable) {
        throw new Error(locale === 'en'
          ? 'Directions are not available right now. Please try again later.'
          : 'Dịch vụ chỉ đường đang tạm ngưng. Bạn thử lại sau nhé.')
      }

      const lock = await resolveClassSlot({
        visit: constraints.fixed_visit, start: startAt.toISOString(), end: returnAt.toISOString(),
        group: constraints.group_size!, budget: constraints.budget_vnd!, locale,
      }, getExperiences)
      return {
        start_at: startAt.toISOString(),
        end_at: returnAt.toISOString(),
        group_size: constraints.group_size!,
        budget_vnd: constraints.budget_vnd!,
        transport_mode: constraints.travel_mode,
        intent_weights: constraints.intent_weights,
        required_slot_id: lock?.slot_id,
        locked_experience_ids: lock ? [lock.experience_id] : [],
        locked_poi_ids: [...new Set([...lockedPlaces.map(place => place.poiId), ...(lock ? [lock.poi_id] : [])])],
        origin_latitude: origin.latitude,
        origin_longitude: origin.longitude,
        origin_label: origin.name,
        destination_latitude: destination.latitude,
        destination_longitude: destination.longitude,
        destination_label: destination.name,
      }
  }

  async function createPreview() {
    if (!canPreviewItinerary) return
    setError('')
    setCreating(true)
    try {
      const request = await buildPlanRequest()
      const result = await previewItinerary(request)
      setPreviewRequest(request)
      setPlanPreview(result)
      setPreviewSelectedId(result.stops[0]?.id ?? '')
    } catch (reason) {
      setError(getChatError(reason, locale))
    } finally {
      setCreating(false)
    }
  }

  async function savePreview() {
    if (!canSavePreview || !planPreview || !previewRequest) return
    setError('')
    setCreating(true)
    setSavingPreview(true)
    try {
      const result = await confirmItinerary(previewRequest, planPreview.confirmation_token)
      navigate(`/itinerary/${result.itinerary_id}`, { state: { itinerary: result } })
    } catch (reason) {
      const detail = (reason as { response?: { status?: number; data?: { detail?: { code?: string; message?: string; preview?: PlanPreview } } } })?.response?.data?.detail
      if (detail?.preview) {
        setPlanPreview(detail.preview)
        setPreviewSelectedId(detail.preview.stops[0]?.id ?? '')
          setError(locale === 'en'
          ? 'Availability changed. Review the updated route, then save it again.'
          : 'Tình trạng chỗ hoặc tuyến đã thay đổi. Hãy xem lại lịch trình mới rồi xác nhận lưu lần nữa.')
      } else if (detail?.code === 'PREVIEW_INVALID' || detail?.code === 'PREVIEW_STALE') {
        setPlanPreview(null)
        setPreviewRequest(null)
        setError(locale === 'en'
          ? 'This preview expired or is no longer available. Generate a new preview to continue.'
          : 'Bản xem trước đã hết hạn hoặc không còn khả dụng. Hãy tạo bản xem trước mới để tiếp tục.')
      } else {
        setError(getChatError(reason, locale))
      }
    } finally {
      setCreating(false)
      setSavingPreview(false)
    }
  }

  const en = locale === 'en'
  const lastMessage = messages[messages.length - 1]
  const voice = useVoice({ en, busy: busy || creating, draft, onDraft: setDraft, max: 1000,
    replay: lastMessage?.role === 'assistant' ? lastMessage.text : '' })
  const modeLabels: Record<ChatConstraints['travel_mode'], string> = {
    motorcycle: locale === 'en' ? 'Motorbike' : 'Xe máy',
    walking: locale === 'en' ? 'Walking' : 'Đi bộ',
    car: locale === 'en' ? 'Car / Taxi' : 'Ô tô',
    transit: locale === 'en' ? 'Bus / Transit' : 'Xe buýt / Công cộng',
  }

  const intents = Object.entries(constraints?.intent_weights ?? {}).filter(([, weight]) => weight > 0).sort((a, b) => b[1] - a[1])
    .map(([key]) => intentLabels[key] ?? tagLabel(key, locale))
  const facts: Array<[string, string | null]> = [
    [t('chat.group'), constraints?.group_size ? `${constraints.group_size} ${t('chat.peopleUnit')}` : null],
    [t('chat.timeWindow'), constraints?.start_time && constraints?.return_deadline ? `${constraints.start_time} ${en ? 'to' : 'đến'} ${constraints.return_deadline}` : null],
    [t('chat.budget'), constraints?.budget_vnd != null ? formatMoney(constraints.budget_vnd) : null],
    [t('chat.transport'), constraints?.travel_mode_confirmed ? modeLabels[constraints.travel_mode] : null],
    [t('chat.intents'), intents.length ? intents.join(', ') : null],
  ]
  const poiSelect = (id: string, label: string, value: string, prompt: string, set: (value: string) => void) => (
    <label className="field-group-3d" htmlFor={id}>
      <span>{label}</span>
      <select id={id} value={value} disabled={!pois.length || creating} onChange={(event) => { invalidatePreview(); set(event.target.value) }}>
        <option value="">{prompt}</option>
        {pois.map((poi) => <option key={poi.id} value={poi.id}>{poi.name}{poi.district ? ` (${areaLabel(poi.district)})` : ''}</option>)}
      </select>
    </label>
  )

  return (
    <div className="page-wrap edit-page">
      <header className="page-head">
        <h1>{en ? 'Change your itinerary' : 'Chỉnh lịch trình của bạn'}</h1>
        <p>{en ? 'Say what to add, remove or swap. Nothing is saved until you confirm.' : 'Nhắn điều bạn muốn thêm, bỏ hoặc đổi. Lịch chỉ được lưu khi bạn xác nhận.'}</p>
      </header>

      <div className="edit-cols">
        <section className="edit-chat" aria-label={t('chat.tabChat')}>
          <div className="ask-feed" ref={feedContainerRef} onScroll={handleFeedScroll} aria-live="polite" aria-relevant="additions text">
            {messages.map((message) => (
              <div key={message.id} className={message.role === 'user' ? 'ask-me' : 'ask-text'}>
                <FormattedChatMessage content={message.text} />
                {message.assistantMode === 'local_fallback' && (
                  <small>{en ? 'The AI is unavailable, so this answer follows fixed rules. Please check it.' : 'AI đang tạm nghỉ, câu trả lời này theo quy tắc có sẵn. Hãy kiểm tra lại.'}</small>
                )}
              </div>
            ))}
            {busy && <Working>{t('chat.thinking')}</Working>}
          </div>

          {quickSuggestions.length > 0 && (
            <div className="ask-chips" role="group" aria-label={t('chat.quickSuggestions')}>
              {quickSuggestions.map((item) => (
                <button key={item.label} type="button" className="chip" onClick={() => applySuggestion(item.text)} title={item.text}>{item.label}</button>
              ))}
            </div>
          )}

          <Composer id="chat-message" voice={voice.controls} capture={voice.capture} value={draft} onChange={setDraft} onSubmit={() => void submitMessage()} busy={busy} disabled={creating}
            label={t('chat.placeholder')} placeholder={t('chat.composerPlaceholder')} submit={t('chat.send')} maxLength={1000} />
          <button type="button" className="ask-restart" onClick={startNewConversation} disabled={busy || creating}>{t('chat.newChatBtn')}</button>
        </section>

        <aside className="edit-side">
          {planPreview && (
            <section ref={previewRef} aria-label={en ? 'Itinerary preview' : 'Bản xem trước lịch trình'}>
              <h2>{en ? 'Preview' : 'Bản xem trước'}</h2>
              <MapAdapter
                points={previewMapPoints}
                selectedId={previewSelectedId}
                onSelect={setPreviewSelectedId}
                routes={previewMapRoutes}
                compact
                pointSourceLabel={en ? 'Stops in this preview' : 'Điểm dừng trong bản xem trước'}
                mapFooterLabel={[
                  en ? 'Not saved yet' : 'Chưa lưu',
                  planPreview.routes?.some((leg) => leg.provider === 'goong_directions_v2') && 'Goong Directions',
                  planPreview.routes?.some((leg) => leg.provider === 'valhalla_pedestrian') && 'Valhalla, © OpenStreetMap contributors',
                  planPreview.routes?.some((leg) => leg.provider === 'mock') && (en ? 'simulated route' : 'đường đi mô phỏng'),
                ].filter(Boolean).join(', ')}
              />
              {!previewMapRoutes.length && <p className="edit-note">{en ? 'The road path is not available. Stops are still shown in order.' : 'Chưa vẽ được đường đi. Các điểm dừng vẫn hiện theo thứ tự.'}</p>}
              <ol className="route-line">
                {planPreview.stops.map((stop) => (
                  <li key={stop.id} className="is-stop">
                    <button type="button" onClick={() => setPreviewSelectedId(stop.id)} aria-pressed={previewSelectedId === stop.id}>
                      <time>{formatTimeOnly(new Date(stop.start_at), locale)}</time>
                      <strong>{stop.poi.name || stop.name}</strong>
                      <span>{stop.duration_min} {en ? 'min' : 'phút'}, {priceText(stop, planPreview.group_size, locale)}</span>
                    </button>
                  </li>
                ))}
              </ol>
              <p className="edit-total"><span>{en ? 'Total' : 'Tổng'}</span><strong>{tripTotal(planPreview, locale)}</strong></p>
              <button type="button" className="btn-mark" onClick={() => void savePreview()} disabled={!canSavePreview}>{savingPreview ? (en ? 'Saving…' : 'Đang lưu…') : (en ? 'Save itinerary' : 'Lưu lịch trình')}</button>
            </section>
          )}

          <section>
            <h2>{t('chat.conditionsCardTitle')}</h2>
            <dl>{facts.map(([label, value]) => <div key={label}><dt>{label}</dt><dd className={value ? undefined : 'is-none'}>{value ?? t('chat.unspecified')}</dd></div>)}</dl>
            {constraints?.fixed_visit && <p className="edit-note">{constraints.fixed_visit.name} · {constraints.fixed_visit.start_time}</p>}
            {unsupportedTravelMode && !routingUnavailable && <p className="edit-note is-warn">{en ? 'Directions are not available for this way of travelling. Choose motorbike, walking or car.' : 'Chưa chỉ đường được cho phương tiện này. Hãy chọn xe máy, đi bộ hoặc ô tô.'}</p>}
            {routingUnavailable && <p className="edit-note is-warn">{en ? 'Directions are not available right now.' : 'Dịch vụ chỉ đường đang tạm ngưng.'}</p>}
          </section>

          <section>
            <h2>{t('chat.routeSectionTitle')}</h2>
            {poiError ? <p className="ask-note is-bad" role="alert">{poiError}</p> : (
              <div className="edit-fields">
                {poiSelect('origin-poi-select', t('chat.originRequired'), originId, t('chat.originSelectPrompt'), setOriginId)}
                {poiSelect('destination-poi-select', t('chat.destRequired'), destinationId, t('chat.destSelectPrompt'), setDestinationId)}
                <label className="field-group-3d" htmlFor="trip-date-input">
                  <span>{t('chat.tripDateLabel')}</span>
                  <input id="trip-date-input" type="date" value={date} min={localDate(new Date())} disabled={creating} onChange={(event) => { invalidatePreview(); setDate(event.target.value) }} />
                </label>
              </div>
            )}
          </section>

          {lockedPlaces.length > 0 && (
            <section>
              <h2>{en ? 'Places to keep' : 'Điểm cần giữ'}</h2>
              <div className="edit-fields">
                {lockedPlaces.map((place, index) => (
                  <label key={`${index}-${place.name}`} className="field-group-3d">
                    <span>{place.name}</span>
                    <select value={place.poiId} disabled={creating} onChange={(event) => { invalidatePreview(); setLockedOverrides((current) => ({ ...current, [index]: event.target.value })) }}>
                      <option value="">{t('chat.selectPoi')}</option>
                      {pois.map((poi) => <option key={poi.id} value={poi.id}>{poi.name}</option>)}
                    </select>
                    {!place.poiId && <small className="is-warn">{en ? 'Choose the matching place.' : 'Hãy chọn địa điểm tương ứng.'}</small>}
                  </label>
                ))}
              </div>
            </section>
          )}

          {error && <p className="ask-note is-bad" role="alert">{error}</p>}
          <button type="button" className={planPreview ? 'btn-line' : 'btn-mark'} onClick={() => void createPreview()} disabled={!canPreviewItinerary}>
            {creating && !savingPreview ? (en ? 'Checking the route…' : 'Đang kiểm tra lịch trình…') : planPreview ? (en ? 'Preview again' : 'Xem trước lại') : (en ? 'Preview itinerary' : 'Xem trước lịch trình')}
          </button>
          {!canPreviewItinerary && !busy && !creating && (
            <p className="edit-note">{!constraints?.is_complete
              ? (en ? 'Fill in the missing trip details first.' : 'Hãy bổ sung các điều kiện còn thiếu.')
              : (en ? 'Choose a date, both route points and a way to travel.' : 'Hãy chọn ngày đi, hai đầu tuyến và phương tiện.')}</p>
          )}
        </aside>
      </div>
    </div>
  )
}
