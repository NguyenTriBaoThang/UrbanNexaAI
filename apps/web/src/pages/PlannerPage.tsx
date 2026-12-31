import { readPlannerLeg } from '../components/trip/directions'
import { referenceHeading, referenceNote, referencePrice } from '../components/trip/stopFacts'
import { dropClass, hasUnusableLock, inclusiveDays, keptSessions, matchChatStops, plannerInterests, slotLocks, unusedInDays } from '../components/trip/plannerTransfer'
import { lazy, Suspense, useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import {
  ArrowRight,
  Minus,
  Plus,
  Search,
  Utensils,
  Coffee,
  Palette,
  Landmark,
  Trees,
  MapPin as PlannerPin,
  Drama,
  ShoppingBag,
  HeartPulse,
  Bike,
  Car,
  Footprints,
  Check,
  X,
} from 'lucide-react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { apiErrorMessage, createItinerary, geocodeAddress, getExperiences, getMyBookings, getPOIs, getRoutingCapabilities, getItinerarySuggestions, type ItinerarySuggestion, type ItinerarySuggestions } from '../api/client'
import type { GeocodeResponse, Itinerary, ItineraryStop, PlanRequest, POI, RoutingCapabilities } from '../types'
import { categoryHue } from '../categories'
import { useTranslation } from '../i18n'
import { useAuth } from '../auth'
import { newTrip, useJourney, useTripField } from '../journey'
import { ItinerarySuggestions as SuggestionsPanel } from '../components/journey/ItinerarySuggestions'
import { PlannerChatBrief } from '../components/journey/PlannerChatBrief'
import { fetchM5Top5, saveM5Plan, type M5PlanCandidate, type M5Top5Response, type StructuredTripRequest } from '../api/m3m5'
import { M5Top5ComparisonPanel } from '../components/m5/M5Top5ComparisonPanel'
import { TastePicker, tasteName } from '../components/planner/TastePicker'
import { handOver, withTabStore } from '../components/trip/draftStore'
import { buildTripRequest, leaveChat, placesProblem, usesTop5, type PlaceList, type Point } from '../components/trip/tripRequest'

// Loaded only when the traveller asks to see a plan on the map.
const MapAdapter = lazy(() => import('../components/map/MapAdapter').then((module) => ({ default: module.MapAdapter })))

const budgetPresets = [500000, 1000000, 2000000, 3500000]

const plannerIntentIcons = {
  food: Utensils,
  coffee: Coffee,
  handicraft: Palette,
  culture: Landmark,
  nature: Trees,
  sightseeing: PlannerPin,
  entertainment: Drama,
  shopping: ShoppingBag,
  relaxation: HeartPulse,
}

const transportIcons = {
  motorcycle: Bike,
  car: Car,
  walking: Footprints,
}

const today = () =>
  new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date())

const addDays = (value: string, days: number) => {
  const [year, month, day] = value.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day + days)).toISOString().slice(0, 10)
}

const scrollMotion = (): ScrollBehavior => matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'

/** The one-day planner's API takes at most this many wanted places. */
const MAX_PICKED = 12

const pinnedExperiences = (stops: ItineraryStop[]) =>
  stops.flatMap((stop) => stop.experience_id ? [{ id: stop.experience_id, name: stop.name, poiId: stop.poi.id }] : [])
const freeVisits = (stops: ItineraryStop[]) => stops.flatMap((stop) => stop.experience_id ? [] : [stop.poi.id])

export function PlannerPage() {
  const { t, locale } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const { user } = useAuth()
  const { trip, setTrip, toggleChatRouteStop } = useJourney()

  const intents = useMemo(() => [
    { id: 'food', label: t('home.catFood'), desc: t('home.catFoodDesc') },
    { id: 'coffee', label: locale === 'en' ? 'Cafe' : 'Cafe', desc: locale === 'en' ? 'Cafes and coffee stops' : 'Quán cafe và điểm dừng uống cà phê' },
    { id: 'handicraft', label: t('home.catCraft'), desc: t('home.catCraftDesc') },
    { id: 'culture', label: t('home.catCulture'), desc: t('home.catCultureDesc') },
    { id: 'nature', label: t('home.catNature'), desc: t('home.catNatureDesc') },
    { id: 'sightseeing', label: locale === 'en' ? 'Sightseeing' : 'Tham quan', desc: locale === 'en' ? 'Landmarks and photo stops' : 'Địa danh và điểm ngắm cảnh, chụp ảnh' },
    { id: 'entertainment', label: locale === 'en' ? 'Entertainment' : 'Giải trí', desc: locale === 'en' ? 'Shows and lively activities' : 'Biểu diễn và hoạt động sôi động' },
    { id: 'shopping', label: locale === 'en' ? 'Shopping' : 'Mua sắm', desc: locale === 'en' ? 'Markets and shopping stops' : 'Chợ và điểm mua sắm' },
    {
      id: 'relaxation',
      label: locale === 'en' ? 'Wellness & Relaxation' : 'Thư giãn & Phục hồi',
      desc: locale === 'en' ? 'Herbal tea, singing bowls' : 'Trà thảo mộc, chuông xoay Tây Tạng',
    },
  ], [t, locale])

  const transportModes = useMemo(() => [
    { id: 'motorcycle', label: locale === 'en' ? 'Motorcycle' : 'Xe máy', note: locale === 'en' ? 'Goong motorcycle profile' : 'Tuyến xe máy từ Goong' },
    { id: 'car', label: locale === 'en' ? 'Car' : 'Ô tô', note: locale === 'en' ? 'Goong car profile' : 'Tuyến ô tô từ Goong' },
    { id: 'walking', label: locale === 'en' ? 'Walking' : 'Đi bộ', note: locale === 'en' ? 'Pedestrian network' : 'Mạng đường đi bộ' },
  ], [locale])

  const [date, setDate] = useTripField('date')
  const [durationDays, setDurationDays] = useTripField('durationDays')
  const [startTime, setStartTime] = useTripField('startTime')
  const [endTime, setEndTime] = useTripField('endTime')
  const [groupSize, setGroupSize] = useTripField('groupSize')
  const [budget, setBudget] = useTripField('budget')
  const [transport, setTransport] = useTripField('transport')
  const [selectedIntents, setSelectedIntents] = useTripField('intents')
  const [pois, setPois] = useState<POI[]>([])
  const [placeList, setPlaceList] = useState<PlaceList>('loading')
  const [listTry, setListTry] = useState(0)
  const [lockedPois, setLockedPois] = useTripField('lockedPois')
  // Place and experience pages link here with ?poi=<id> so the chosen place is already on the list.
  const [searchParams] = useSearchParams()
  useEffect(() => {
    const ids = searchParams.getAll('poi')
    if (ids.length) setLockedPois((current) => [...new Set([...current, ...ids])])
  }, [searchParams, setLockedPois])
  const [poiSearch, setPoiSearch] = useState('')
  const [originId, setOriginId] = useTripField('originId')
  const [destinationId, setDestinationId] = useTripField('destinationId')
  const [originAddress, setOriginAddress] = useState('')
  const [destinationAddress, setDestinationAddress] = useState('')
  const [originGeocode, setOriginGeocode] = useState<GeocodeResponse | null>(null)
  const [destinationGeocode, setDestinationGeocode] = useState<GeocodeResponse | null>(null)
  const [originResolved, setOriginResolved] = useState<GeocodeResponse['results'][number] | null>(null)
  const [destinationResolved, setDestinationResolved] = useState<GeocodeResponse['results'][number] | null>(null)
  const [geocoding, setGeocoding] = useState<'origin' | 'destination' | null>(null)
  const [routingCapabilities, setRoutingCapabilities] = useState<RoutingCapabilities | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [suggestions, setSuggestions] = useState<{ key: string; data: ItinerarySuggestions } | null>(null)
  const [top5, setTop5] = useState<{ key: string; request: StructuredTripRequest; data: M5Top5Response } | null>(null)
  const [mapped, setMapped] = useState<{ planId: string; stopId?: string } | null>(null)
  const [saveState, setSaveState] = useState<{ planId: string; error?: string } | null>(null)
  const saving = Boolean(saveState && !saveState.error)
  const [customizing, setCustomizing] = useState(false)
  const suggestionsRef = useRef<HTMLElement>(null)
  const mapRef = useRef<HTMLElement>(null)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const plansHeadingRef = useRef<HTMLHeadingElement>(null)
  const latestSubmit = useRef(0)
  const latestKey = useRef('')
  const placesTitleRef = useRef<HTMLHeadingElement>(null)
  const reloadRef = useRef<HTMLButtonElement>(null)
  const appliedChatRouteTrip = useRef<number | null>(null)
  const autoSuggestedChatTrip = useRef<number | null>(null)
  const editSource = (location.state as { editItinerary?: Itinerary } | null)?.editItinerary
  const oneDay = usesTop5({ days: durationDays, editing: Boolean(editSource), fromChat: Boolean(trip.chatContext) })
  // The older planner takes fewer places. What it cannot take stays picked, for when the trip is one day again.
  const usableLocks = lockedPois.filter((id) => pois.some((poi) => poi.id === id))
  const lockUnusable = placeList === 'ready' && hasUnusableLock([...lockedPois, ...searchParams.getAll('poi'), ...freeVisits(editSource?.stops ?? [])], pois)
  const appliedEditId = useRef('')
  useEffect(() => {
    if (!editSource || appliedEditId.current === editSource.itinerary_id) return
    appliedEditId.current = editSource.itinerary_id
    const zone = 'Asia/Ho_Chi_Minh'
    const localDate = (value: string) => new Intl.DateTimeFormat('en-CA', { timeZone: zone }).format(new Date(value))
    const localTime = (value: string) => new Intl.DateTimeFormat('en-GB', {
      timeZone: zone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }).format(new Date(value))
    const sourceStartAt = editSource.start_at ?? editSource.stops[0]?.start_at
    setDate(localDate(sourceStartAt || new Date().toISOString()))
    if (sourceStartAt) setStartTime(localTime(sourceStartAt))
    if (editSource.return_deadline) setEndTime(localTime(editSource.return_deadline))
    if (editSource.group_size) setGroupSize(editSource.group_size)
    if (editSource.budget_vnd != null) setBudget(editSource.budget_vnd)
    if (editSource.transport_mode) setTransport(editSource.transport_mode)
    if (editSource.intent_weights) setSelectedIntents(plannerInterests(Object.entries(editSource.intent_weights).filter(([, weight]) => weight > 0).map(([intent]) => intent)))
    const days = sourceStartAt && editSource.return_deadline
      ? inclusiveDays(localDate(sourceStartAt), localDate(editSource.return_deadline)) : 1
    // The old planner holds a time slot by its experience and a free visit by its place.
    setLockedPois(freeVisits(editSource.stops))
    setTrip((current) => ({
      ...current,
      durationDays: days,
      chatContext: null, concierge: null, fixedVisit: null,
      demo: editSource.data_mode !== 'real',
      selected: pinnedExperiences(editSource.stops),
    }))
    setOriginId('')
    setDestinationId('')
    const originText = editSource.origin_label || (locale === 'en' ? 'Current trip origin' : 'Điểm xuất phát của lịch trình')
    const destinationText = editSource.destination_label || (locale === 'en' ? 'Current trip destination' : 'Điểm đến của lịch trình')
    if (editSource.origin_latitude != null && editSource.origin_longitude != null) {
      setOriginAddress(originText)
      setOriginResolved({ formatted_address: originText, latitude: editSource.origin_latitude, longitude: editSource.origin_longitude, place_id: null })
      setOriginGeocode(null)
    } else {
      setOriginAddress('')
      setOriginResolved(null)
      setOriginGeocode(null)
    }
    if (editSource.destination_latitude != null && editSource.destination_longitude != null) {
      setDestinationAddress(destinationText)
      setDestinationResolved({ formatted_address: destinationText, latitude: editSource.destination_latitude, longitude: editSource.destination_longitude, place_id: null })
      setDestinationGeocode(null)
    } else {
      setDestinationAddress('')
      setDestinationResolved(null)
      setDestinationGeocode(null)
    }
    setCustomizing(true)
    setSuggestions(null)
  }, [editSource, locale, setBudget, setDate, setEndTime, setGroupSize, setLockedPois, setOriginId, setSelectedIntents, setStartTime, setDestinationId, setTransport, setTrip])
  const inputKey = JSON.stringify([trip, originAddress, destinationAddress, originResolved, destinationResolved])
  useEffect(() => { latestKey.current = inputKey }, [inputKey])
  const currentSuggestions = suggestions?.key === inputKey ? suggestions.data : null
  const currentTop5 = oneDay && top5?.key === inputKey ? top5 : null
  const mappedPlan = currentTop5?.data.plans.find((plan) => plan.plan_id === mapped?.planId)
  const mapTitle = mappedPlan ? t('planner.planMap', { number: currentTop5!.data.plans.indexOf(mappedPlan) + 1 }) : ''
  useEffect(() => {
    if (currentTop5) plansHeadingRef.current?.focus({ preventScroll: true })
    if (currentSuggestions || currentTop5) suggestionsRef.current?.scrollIntoView({ behavior: scrollMotion(), block: 'start' })
  }, [suggestions, top5])
  useEffect(() => {
    if (mapped) mapRef.current?.scrollIntoView({ behavior: scrollMotion(), block: 'nearest' })
  }, [mapped])

  async function savePlan(plan: M5PlanCandidate) {
    if (!currentTop5) return
    if (!user) {
      withTabStore((store) => handOver(store, JSON.stringify(trip)))
      navigate('/login', { state: { from: '/planner' } })
      return
    }
    setSaveState({ planId: plan.plan_id })
    try {
      const saved = await saveM5Plan(plan, currentTop5.request)
      navigate(`/itinerary/${saved.itinerary_id}`)
    } catch (reason) {
      const message = planError(reason, 'planner.saveFailed')
      // An edit during the save took the card away, so the form says it.
      const shown = latestKey.current === currentTop5.key
      setSaveState(shown ? { planId: plan.plan_id, error: message } : null)
      if (!shown) setError(message)
    }
  }

  /** The API's own text is in one language and may name codes, except for the sign-in errors that have a translation. */
  function planError(reason: unknown, fallback: 'planner.saveFailed' | 'planner.planFailed') {
    const status = (reason as { response?: { status?: number } }).response?.status
    if (status === 401) return apiErrorMessage(reason, locale)
    return t(status === 409 ? 'planner.planChanged' : status === 403 ? 'planner.notAllowed' : status === 422 ? 'planner.checkInput' : fallback)
  }

  async function chooseSuggestion(option: ItinerarySuggestion) {
    setLoading(true)
    setError('')
    try {
      const chosenStops = option.preview.stops
      const result = await createItinerary({
        ...option.request,
        excluded_experience_ids: [],
        locked_experience_ids: chosenStops.flatMap((stop) => stop.experience_id ?? []),
        locked_poi_ids: [...new Set(chosenStops.map((stop) => stop.poi.id))],
        preferred_slot_ids: chosenStops.flatMap((stop) => stop.slot_id ?? []),
      })
      navigate(`/itinerary/${result.itinerary_id}`, { state: { itinerary: result } })
    } catch (reason) {
      setError(apiErrorMessage(reason, locale))
    } finally { setLoading(false) }
  }

  function customizeSuggestion(option: ItinerarySuggestion) {
    setTrip((current) => ({ ...current, selected: pinnedExperiences(option.preview.stops) }))
    setCustomizing(true)
    setSuggestions(null)
    document.querySelector('.planner-form-3d')?.scrollIntoView({ behavior: scrollMotion(), block: 'start' })
  }


  useEffect(() => {
    let active = true
    setPlaceList((current) => current === 'failed' || current === 'retrying' ? 'retrying' : 'loading')
    void (oneDay ? getPOIs('citywide') : getPOIs('pilot', !trip.demo)).then((items) => {
      if (!active) return
      // Only the one-day planner can schedule community places.
      const offered = oneDay ? items : items.filter((poi) => poi.verification_status !== 'community')
      setPois(offered)
      setPlaceList('ready')
      if (reloadRef.current && document.activeElement === reloadRef.current) placesTitleRef.current?.focus()
      // A place that left the whole city list is gone: it could not be unticked and would fail every plan.
      if (oneDay) setLockedPois((current) => current.filter((id) => offered.some((poi) => poi.id === id)))
    }).catch(() => { if (active) { setPois([]); setPlaceList('failed') } })
    return () => { active = false }
  }, [trip.demo, oneDay, listTry])

  useEffect(() => {
    void getRoutingCapabilities().then((capabilities) => {
      setRoutingCapabilities(capabilities)
      setTransport((current) => capabilities.supported_modes.includes(current)
        ? current
        : capabilities.supported_modes[0] || current)
    }).catch(() => undefined)
  }, [])

  const visibleTransportModes = transportModes.filter((mode) =>
    !routingCapabilities || routingCapabilities.supported_modes.includes(mode.id)
  )

  const toggleIntent = (id: string) => {
    setSelectedIntents((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id]
    )
  }

  const chooseTransport = (mode: string) => {
    setTransport(mode)
    setTrip((current) => current.chatContext
      ? { ...current, chatContext: { ...current.chatContext, travelMode: mode } }
      : current)
  }

  const toggleLockPoi = (id: string) => {
    setLockedPois((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id]
    )
  }

  const startHour =
    parseInt(startTime.split(':')[0], 10) + parseInt(startTime.split(':')[1], 10) / 60
  const endHour =
    parseInt(endTime.split(':')[0], 10) + parseInt(endTime.split(':')[1], 10) / 60
  const totalHours = Math.max(0, Math.round(((durationDays - 1) * 24 + endHour - startHour) * 10) / 10)
  const durationLabel = durationDays > 1
    ? (locale === 'en' ? `${durationDays} days, return by ${endTime} on the final day` : `${durationDays} ngày, về trước ${endTime} ngày cuối`)
    : totalHours > 0 ? t('planner.durationHours', { hours: totalHours }) : t('planner.checkHours')
  const chatContext = trip.chatContext
  const concierge = trip.concierge
  const fromChat = Boolean(chatContext || concierge || trip.fixedVisit)
  const leg = useMemo(() => readPlannerLeg(searchParams), [searchParams])
  const appliedLeg = useRef<string | null>(null)
  const legUnavailable = leg && placeList === 'ready' && (
    !pois.some((p) => p.id === leg.destinationId) ||
    (leg.originId && !pois.some((p) => p.id === leg.originId)) ||
    !visibleTransportModes.some((m) => m.id === leg.transport)
  )
  useEffect(() => {
    // Do not overwrite a chat itinerary, slot lock, or subsequent manual edits.
    if (!leg || fromChat || editSource || placeList !== 'ready' || legUnavailable || appliedLeg.current === location.key) return
    appliedLeg.current = location.key
    setOriginResolved(null)
    setDestinationResolved(null)
    setOriginGeocode(null)
    setDestinationGeocode(null)
    setOriginAddress('')
    setDestinationAddress('')
    setTrip((current) => ({ ...current, ...leg }))
  }, [leg, fromChat, editSource, placeList, legUnavailable, location.key, setTrip])
  useEffect(() => {
    if (!concierge || editSource) return
    const point = (p: StructuredTripRequest['origin']) => ({
      formatted_address: p.label || [p.latitude, p.longitude].join(', '),
      latitude: p.latitude, longitude: p.longitude, place_id: null,
    })
    if (!originId) setOriginResolved(point(concierge.origin))
    if (!destinationId) setDestinationResolved(point(concierge.destination))
  }, [concierge, editSource])
  // Seats the traveller has booked or holds, among the sessions of the chat's plan.
  const [booked, setBooked] = useState<string[]>([])
  const hasLocks = Boolean(user && concierge?.locked_slots?.length)
  useEffect(() => {
    if (!hasLocks) return
    void getMyBookings().then((bookings) => setBooked(bookings.flatMap(({ status, slot_id, hold_expires_at: until }) =>
      status === 'confirmed' || status === 'cancellation_requested'
        || ((status === 'pending_provider' || status === 'awaiting_payment') && until && Date.parse(until) > Date.now()) ? [slot_id] : []))).catch(() => undefined)
  }, [hasLocks])
  const sessions = keptSessions(trip, booked)
  const dropSession = (id: string) => setTrip((current) => ({ ...current,
    concierge: current.concierge && { ...current.concierge, locked_slots: current.concierge.locked_slots?.filter((lock) => lock.slot_id !== id) },
  }))
  // "28/12, 10:00" reads the same in both languages; vi-VN writes "10:00 28-12".
  const clock = (iso: string) => new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit',
    day: '2-digit', month: '2-digit', hourCycle: 'h23' }).format(new Date(iso))
  const placeNames = (ids: string[] = []) => {
    const names = ids.filter((id) => !lockedPois.includes(id)).map((id) => trip.chatNames?.places[id] ?? pois.find((poi) => poi.id === id)?.name)
    const unnamed = names.filter((name) => !name).length
    return [...names.filter(Boolean), ...(unnamed ? [t('ask.unnamed', { count: unnamed })] : [])].join(', ')
  }
  const chatPlaces = [[t('ask.wanted'), placeNames(concierge?.prefer_poi_ids)], [t('ask.leftOut'), placeNames(concierge?.excluded_poi_ids)]].filter(([, names]) => names)
  const unused = durationDays > 1 ? unusedInDays(trip, { t, taste: (group, code) => tasteName(group, code, locale) }) : []
  const hasOrigin = Boolean(originResolved || originId)
  const hasReturnPoint = Boolean(destinationResolved || destinationId)
  const plannerRequirements = chatContext ? [
    { id: 'date', label: locale === 'en' ? 'Departure date' : 'Ngày khởi hành', complete: Boolean(date), anchor: 'planner-trip-date' },
    { id: 'transport', label: locale === 'en' ? 'Transport mode' : 'Phương tiện', complete: Boolean(chatContext.travelMode), anchor: 'planner-transport' },
    { id: 'origin', label: locale === 'en' ? 'Start point' : 'Điểm xuất phát', complete: hasOrigin, anchor: 'planner-endpoints' },
    { id: 'return', label: locale === 'en' ? 'Return point' : 'Điểm quay về', complete: hasReturnPoint, anchor: 'planner-endpoints' },
  ] : []
  const tripEndDate = date ? addDays(date, durationDays - 1) : ''

  useEffect(() => {
    if (!chatContext?.routeStart || !chatContext.routeEnd || appliedChatRouteTrip.current === chatContext.tripId) return
    appliedChatRouteTrip.current = chatContext.tripId
    setOriginId('')
    setDestinationId('')
    setOriginAddress('')
    setDestinationAddress('')
    setOriginGeocode(null)
    setDestinationGeocode(null)
    setOriginResolved({ formatted_address: chatContext.routeStart.name, latitude: chatContext.routeStart.latitude,
      longitude: chatContext.routeStart.longitude, place_id: null })
    setDestinationResolved({ formatted_address: chatContext.routeEnd.name, latitude: chatContext.routeEnd.latitude,
      longitude: chatContext.routeEnd.longitude, place_id: null })
  }, [chatContext?.tripId, chatContext?.routeStart, chatContext?.routeEnd, setOriginId, setDestinationId])

  useEffect(() => {
    if (!chatContext || !chatContext.routeStops.length || !chatContext.routeStart || !chatContext.routeEnd
      || !originResolved || !destinationResolved || !date || date < today() || !chatContext.travelMode
      || placeList !== 'ready' || autoSuggestedChatTrip.current === chatContext.tripId) return
    autoSuggestedChatTrip.current = chatContext.tripId
    const timer = window.setTimeout(() => (document.getElementById('planner-form') as HTMLFormElement | null)?.requestSubmit(), 0)
    return () => window.clearTimeout(timer)
  }, [chatContext, originResolved, destinationResolved, date, placeList])

  const tasteText = trip.taste.likes.map((code) => tasteName('gu', code, locale)).join(', ') || t('planner.noTaste')
  const filteredPois = pois.filter((poi) =>
    poi.name.toLowerCase().includes(poiSearch.toLowerCase()) ||
    poi.address.toLowerCase().includes(poiSearch.toLowerCase())
  )
  const filteredChatStops = (chatContext?.routeStops ?? []).filter((stop) =>
    stop.name.toLowerCase().includes(poiSearch.toLowerCase()) || stop.kind.toLowerCase().includes(poiSearch.toLowerCase())
  )

  const endpointSelectValue = (point: GeocodeResponse['results'][number] | null, side: 'origin' | 'destination') => {
    if (!chatContext || !point) return ''
    const endpoint = side === 'origin' ? chatContext.routeStart : chatContext.routeEnd
    if (endpoint && Math.abs(point.latitude - endpoint.latitude) < 0.000001 && Math.abs(point.longitude - endpoint.longitude) < 0.000001) {
      return 'chat-route-endpoint'
    }
    const stop = chatContext.routeStops.find((item) => Math.abs(point.latitude - item.latitude) < 0.000001
      && Math.abs(point.longitude - item.longitude) < 0.000001)
    return stop ? `chat-stop:${stop.placeId}` : ''
  }

  function chooseRoutePoint(side: 'origin' | 'destination', value: string) {
    const isOrigin = side === 'origin'
    const endpoint = isOrigin ? chatContext?.routeStart : chatContext?.routeEnd
    const selectedStopId = value.startsWith('chat-stop:') ? Number(value.slice('chat-stop:'.length)) : null
    const stop = selectedStopId == null ? undefined : chatContext?.routeStops.find((item) => item.placeId === selectedStopId)
    const point = value === 'chat-route-endpoint' ? endpoint : stop
    if (point) {
      const resolved = { formatted_address: point.name, latitude: point.latitude, longitude: point.longitude, place_id: null }
      if (isOrigin) {
        setOriginId(''); setOriginAddress(''); setOriginResolved(resolved); setOriginGeocode(null)
      } else {
        setDestinationId(''); setDestinationAddress(''); setDestinationResolved(resolved); setDestinationGeocode(null)
      }
      return
    }
    if (isOrigin) {
      setOriginId(value); setOriginAddress(''); setOriginResolved(null); setOriginGeocode(null)
    } else {
      setDestinationId(value); setDestinationAddress(''); setDestinationResolved(null); setDestinationGeocode(null)
    }
  }

  async function resolveAddress(which: 'origin' | 'destination') {
    const address = which === 'origin' ? originAddress.trim() : destinationAddress.trim()
    if (address.length < 3) {
      setError(locale === 'en' ? 'Enter at least 3 characters for the address.' : 'Nhập địa chỉ tối thiểu 3 ký tự.')
      return
    }
    setGeocoding(which)
    setError('')
    try {
      const result = await geocodeAddress(address)
      if (which === 'origin') {
        setOriginGeocode(result)
        setOriginResolved(null)
      } else {
        setDestinationGeocode(result)
        setDestinationResolved(null)
      }
      if (result.results.length === 0) {
        setError(locale === 'en' ? 'No address matches were returned. Refine the address.' : 'Không tìm thấy địa chỉ; hãy nhập cụ thể hơn.')
      }
    } catch (reason) {
      setError(apiErrorMessage(reason, locale))
    } finally {
      setGeocoding(null)
    }
  }

  function startOwnPlan() {
    latestSubmit.current++
    setLoading(false)
    setError('')
    setCustomizing(false)
    setOriginAddress('')
    setDestinationAddress('')
    setOriginResolved(null)
    setDestinationResolved(null)
    setOriginGeocode(null)
    setDestinationGeocode(null)
    appliedChatRouteTrip.current = null
    autoSuggestedChatTrip.current = null
    setTrip((current) => leaveChat(current, newTrip()))
    headingRef.current?.focus()
  }

  async function getSlotLocks(start: string, end: string) {
    return slotLocks(trip, { booked, start, end, group: groupSize, budget, locale, stops: chatContext?.routeStops, pois }, getExperiences)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const current = ++latestSubmit.current
    // Leaving the chat trip drops the request that was running for it.
    const fail = (message: string) => { if (current === latestSubmit.current) setError(message) }
    setLoading(true)
    setError('')
    setSaveState(null)
    setSuggestions(null)
    setTop5(null)
    setMapped(null)
    try {
      if (chatContext && !chatContext.travelMode) {
        throw new Error(locale === 'en' ? 'Choose a transport mode before requesting route suggestions.' : 'Hãy chọn phương tiện trước khi tìm tuyến gợi ý.')
      }
      if (!date) throw new Error(locale === 'en' ? 'Choose a departure date first.' : 'Hãy chọn ngày khởi hành trước.')
      const finalDate = addDays(date, durationDays - 1)
      const toIso = (value: string, atDate: string) => new Date(`${atDate}T${value}:00+07:00`).toISOString()
      const startAt = toIso(startTime, date)
      const endAt = toIso(endTime, finalDate)
      if (new Date(endAt) <= new Date(startAt)) {
        throw new Error(locale === 'en' ? 'The return deadline must be after the trip starts.' : 'Giờ về phải sau thời điểm bắt đầu chuyến đi.')
      }
      if (oneDay && lockedPois.length > MAX_PICKED) throw new Error(t('planner.tooManyPicked', { count: lockedPois.length, max: MAX_PICKED }))
      const origin = pois.find((poi) => poi.id === originId)
      const destination = pois.find((poi) => poi.id === destinationId)
      const problem = placesProblem({ list: placeList, oneDay, picks: Boolean(lockedPois.length || chatContext?.selectedRouteStopIds.length),
        pointMissing: Boolean((originId && !origin) || (destinationId && !destination)) })
      if (problem) throw new Error(t(problem))
      if (originAddress.trim() && !originResolved) {
        throw new Error(locale === 'en' ? 'Choose a geocoding result for the origin address first.' : 'Hãy tìm và chọn kết quả địa chỉ điểm xuất phát trước.')
      }
      if (destinationAddress.trim() && !destinationResolved) {
        throw new Error(locale === 'en' ? 'Choose a geocoding result for the return address first.' : 'Hãy tìm và chọn kết quả địa chỉ điểm về trước.')
      }
      const originPoint = originResolved ?? origin
      const destinationPoint = destinationResolved ?? destination
      if (oneDay) {
        if (new Date(startAt) <= new Date()) throw new Error(t('planner.startInPast'))
        const point = (place: typeof originPoint): Point | null => place
          ? { latitude: place.latitude, longitude: place.longitude, label: 'formatted_address' in place ? place.formatted_address : place.name } : null
        const request = buildTripRequest(trip, point(originPoint), point(destinationPoint), await getSlotLocks(startAt, endAt))
        try {
          setTop5({ key: inputKey, request, data: await fetchM5Top5(request) })
        } catch (reason) {
          fail(planError(reason, 'planner.planFailed'))
        }
        return
      }
      if (!originPoint || !destinationPoint) {
        throw new Error(locale === 'en'
          ? 'Choose both a departure point and a return destination so the route and return deadline can be checked.'
          : 'Hãy chọn cả điểm xuất phát và điểm về để kiểm tra đủ lộ trình và giờ về.')
      }
      const chatStops = matchChatStops(chatContext?.routeStops ?? [], chatContext?.selectedRouteStopIds ?? [], pois)
      if (chatStops.missing.length) {
        const message = locale === 'en'
          ? 'These stops have no unique match in the pilot catalog. Deselect them to continue.'
          : 'Các điểm sau chưa khớp duy nhất với danh mục thí điểm. Hãy bỏ chọn để tiếp tục.'
        setError([message, chatStops.missing.join(', ')].join(' '))
        return
      }
      const locks = await getSlotLocks(startAt, endAt)
      if (locks.length > 1 || (locks.length && !locks[0].experience_id)) {
        throw new Error(locale === 'en' ? 'A trip of several days can keep one session only. Choose one day to keep them all.' : 'Lịch nhiều ngày chỉ giữ được một ca. Hãy chọn 1 ngày để giữ đủ các ca bắt buộc.')
      }
      const lock = locks[0]
      const result = await getItinerarySuggestions({
        exclusive_budget: fromChat,
        start_at: startAt,
        end_at: endAt,
        group_size: groupSize,
        budget_vnd: budget,
        transport_mode: transport as PlanRequest['transport_mode'],
        intent_weights: Object.fromEntries(selectedIntents.map((intent) => [intent, 1])),
        require_verified: !trip.demo,
        routing_mode: 'configured',
        required_slot_id: lock?.slot_id,
        locked_experience_ids: [...new Set([...trip.selected.map((item) => item.id), ...(lock?.experience_id ? [lock.experience_id] : [])])],
        locked_poi_ids: [...new Set([...usableLocks, ...chatStops.ids, ...(lock?.poi_id ? [lock.poi_id] : [])])],
        ...(originPoint
          ? {
              origin_latitude: originPoint.latitude,
              origin_longitude: originPoint.longitude,
              origin_label: 'formatted_address' in originPoint ? originPoint.formatted_address : originPoint.name,
            }
          : {}),
        ...(destinationPoint
          ? {
              destination_latitude: destinationPoint.latitude,
              destination_longitude: destinationPoint.longitude,
              destination_label: 'formatted_address' in destinationPoint ? destinationPoint.formatted_address : destinationPoint.name,
            }
          : {}),
      })
      setSuggestions({ key: inputKey, data: result })
      setCustomizing(false)
    } catch (reason) {
      fail(apiErrorMessage(reason, locale))
    } finally {
      if (current === latestSubmit.current) setLoading(false)
    }
  }

  return (
    <div className="planner-page-3d page-wrap">
      <header className="page-head">
        <h1 ref={headingRef} tabIndex={-1}>
          {chatContext
            ? `${locale === 'en' ? 'Plan your trip in' : 'Lập lịch trình tại'} ${chatContext.destinationName}`
            : `${t('planner.headingMain')} ${t('planner.headingHighlight')}`}
        </h1>
        <p>
          {chatContext
            ? (locale === 'en'
              ? `${durationDays} ${durationDays === 1 ? 'day' : 'days'}, ${groupSize} ${groupSize === 1 ? 'traveler' : 'travelers'}, and your chat preferences are ready to edit.`
              : `${durationDays} ngày, ${groupSize} người và các sở thích từ Chat đã sẵn sàng để chỉnh sửa.`)
            : t(oneDay ? 'planner.headingLeadDay' : 'planner.headingLead')}
        </p>
      </header>

      {leg && !editSource && (
        <div className="planner-from-chat" role="status">
          {fromChat
            ? (locale === 'en' ? 'Your existing plan is still active. Leave it below to load the map leg.' : 'Bạn đang giữ lịch trình trước đó. Chọn rời lịch trình bên dưới để dùng chặng từ bản đồ.')
            : placeList !== 'ready' ? null
            : legUnavailable
              ? (locale === 'en' ? 'This place or mode is unavailable for the current plan. Select your route below.' : 'Điểm đi, điểm đến hoặc phương tiện không khả dụng cho lịch này. Hãy chọn lại bên dưới.')
              : <>
                {locale === 'en' ? 'Route imported from the map.' : 'Đã nhận chặng từ bản đồ.'}
                {!leg.originId && !hasOrigin && (locale === 'en' ? ' Choose a start point. GPS was temporary.' : ' Vui lòng chọn điểm đi vì GPS chỉ dùng tạm thời.')}
                {startTime >= endTime && durationDays === 1 && (locale === 'en' ? ' Set a return time after departure.' : ' Hãy chọn giờ về sau giờ đi.')}
              </>}
        </div>
      )}
      {fromChat && <p className="planner-from-chat">{t('planner.fromChat')} <button type="button" className="link-btn" onClick={startOwnPlan}>{t('planner.leaveChat')}</button></p>}
      {trip.fixedVisit && (
        <div className="planner-standalone-summary">
          <div>
            <strong>{trip.fixedVisit.name}, {trip.fixedVisit.start_time}{trip.fixedVisit.day && `, ${locale === 'en' ? 'day' : 'ngày'} ${trip.fixedVisit.day}`}</strong>
            <p>{locale === 'en'
              ? 'Required session from Chat. Planner checks seats and the return deadline before suggesting a route. No booking yet.'
              : 'Ca bắt buộc từ Chat. Planner kiểm tra số chỗ và hạn về trước khi gợi ý tuyến. Chưa đặt chỗ.'}</p>
          </div>
          <button type="button" className="link-btn" onClick={() => setTrip(dropClass)}>{t('planner.dropSession')}</button>
        </div>
      )}
      {chatContext && <PlannerChatBrief context={chatContext} locale={locale} date={date} endDate={tripEndDate}
        durationDays={durationDays} startTime={startTime} endTime={endTime} durationLabel={durationLabel}
        groupSize={groupSize} budget={budget} travelModeLabel={transportModes.find((mode) => mode.id === transport)?.label ?? ''}
        requirements={plannerRequirements} onReturnChat={() => navigate('/chat?mode=workspace')}
        onGoTo={(requirement) => document.getElementById(requirement.anchor)?.scrollIntoView({ behavior: scrollMotion(), block: 'center' })} />}

      {(sessions.length > 0 || chatPlaces.length > 0 || unused.length > 0) && (
        <section className="planner-chat-facts" aria-label={t('planner.chatPlaces')}>
          {chatPlaces.map(([label, names]) => <p key={label}><strong>{label}</strong> {names}</p>)}
          {sessions.length > 0 && <div className="planner-pins">
            <strong>{t('planner.keptSessions')}</strong>
            {sessions.map(({ slot_id: id, name, start_at: at }) => (
              <button key={id} type="button" className="chip" onClick={() => dropSession(id)}>
                {name || t('ask.unnamed', { count: 1 })}{at && `, ${clock(at)}`} <X size={15} aria-hidden="true" /><span className="sr-only">{t('planner.dropSession')}</span>
              </button>
            ))}
          </div>}
          {unused.length > 0 && <p role="status">{t('planner.unusedInDays', { list: unused.join('; ') })}</p>}
        </section>
      )}
      {trip.selected.length > 0 && (
        <section className="planner-pins" aria-label={locale === 'en' ? 'Pinned itinerary stops' : 'Các điểm đang ghim'}>
          <strong>{locale === 'en' ? 'Pinned stops' : 'Đang giữ trong lịch trình'}</strong>
          {trip.selected.map((item) => (
            <button key={item.id} type="button" className="chip"
              onClick={() => setTrip((current) => ({ ...current, selected: current.selected.filter((selected) => selected.id !== item.id) }))}>
              {item.name} <X size={15} aria-hidden="true" /><span className="sr-only">{locale === 'en' ? 'Remove stop' : 'Bỏ địa điểm'}</span>
            </button>
          ))}
          <button type="button" className="link-btn" onClick={() => setTrip((current) => ({ ...current, selected: [] }))}>
            {locale === 'en' ? 'Remove all pins' : 'Bỏ ghim tất cả'}
          </button>
        </section>
      )}
      <div className="planner-grid-3d">
        {/* Main Form */}
        <form id="planner-form" className="planner-form-3d" onSubmit={submit}>
          {lockUnusable && <p className="form-alert-3d" role="status">{locale === 'en' ? 'The place you picked cannot be scheduled yet, so it is not in this plan.' : 'Địa điểm bạn chọn chưa xếp vào lịch trình được nên không có trong kế hoạch này.'}</p>}
          {customizing && !oneDay && <p className="form-alert-3d" role="status">{locale === 'en' ? 'Stops from your chosen option are selected. Remove any in the journey bar above, change your criteria, then request new suggestions.' : 'Đã chọn các trải nghiệm của phương án này. Bạn có thể bỏ từng trải nghiệm trên thanh Hành trình phía trên, sửa thời gian/ngân sách rồi tìm gợi ý lại.'}</p>}
          {oneDay && <TastePicker taste={trip.taste} onChange={(taste) => setTrip((current) => ({ ...current, taste }))} />}
          <div className="form-card-3d">
            <div className="form-card-header">
              <div>
                <h2>{t('planner.step1Title')}</h2>
                <p>{t('planner.step1Desc')}</p>
              </div>
              <div className="duration-preview-chip">
                
                <span>{durationLabel}</span>
              </div>
            </div>

            <div className="form-fields-grid-3">
              <label id="planner-trip-date" className="field-group-3d">
                <span>
                  {t('planner.dateLabel')}
                </span>
                <input
                  required
                  type="date"
                  value={date}
                  min={today()}
                  onChange={(e) => setDate(e.target.value)}
                />
              </label>

              <label className="field-group-3d">
                <span>
                  {t('planner.startTime')}
                </span>
                <input
                  required
                  type="time"
                  value={startTime}
                  onChange={(e) => setStartTime(e.target.value)}
                />
              </label>

              <label className="field-group-3d">
                <span>
                  {t('planner.endTime')}
                </span>
                <input
                  required
                  type="time"
                  value={endTime}
                  onChange={(e) => setEndTime(e.target.value)}
                />
              </label>
            </div>

            <div className="form-fields-grid-3">
              <div className="field-group-3d">
                <span>
                  {t('planner.groupSize')}
                </span>
                <div className="stepper-3d">
                  <button
                    type="button"
                    onClick={() => setGroupSize(Math.max(1, groupSize - 1))}
                    aria-label={locale === 'en' ? 'Fewer people' : 'Bớt người'}
                  >
                    <Minus size={15} />
                  </button>
                  <span className="stepper-value">
                    {t('planner.guestsUnit', { count: groupSize })}
                  </span>
                  <button
                    type="button"
                    onClick={() => setGroupSize(Math.min(30, groupSize + 1))}
                    aria-label={locale === 'en' ? 'More people' : 'Thêm người'}
                  >
                    <Plus size={15} />
                  </button>
                </div>
              </div>

              <div className="field-group-3d">
                <span>
                  {locale === 'en' ? 'Trip duration' : 'Thời lượng chuyến đi'}
                </span>
                <select aria-label={locale === 'en' ? 'Trip duration in days' : 'Số ngày chuyến đi'} value={durationDays}
                  onChange={(event) => setDurationDays(Number(event.target.value))}>
                  {Array.from({ length: 7 }, (_, index) => index + 1).map((days) => (
                    <option key={days} value={days}>{days} {locale === 'en' ? (days === 1 ? 'day' : 'days') : 'ngày'}</option>
                  ))}
                </select>
              </div>

              <div className="field-group-3d">
                <div className="field-label-split">
                  <span>
                    {t('planner.budget')}
                  </span>
                  <span className="budget-calc-sub">
                    {t('planner.budgetPerPerson', {
                      cost: Math.floor(budget / groupSize).toLocaleString('vi-VN'),
                    })}
                  </span>
                </div>
                <input
                  required
                  type="number"
                  aria-label={t('planner.budget')}
                  min={100000}
                  step={50000}
                  value={budget}
                  onChange={(e) => setBudget(Math.max(0, Number(e.target.value)))}
                />
                <div className="budget-presets-row">
                  {budgetPresets.map((amt) => (
                    <button
                      key={amt}
                      type="button"
                      className={`preset-btn ${budget === amt ? 'preset-active' : ''}`}
                      aria-pressed={budget === amt}
                      onClick={() => setBudget(amt)}
                    >
                      {(amt / 1000000).toLocaleString(locale === 'en' ? 'en-US' : 'vi-VN')}{locale === 'en' ? 'M' : ' tr'}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
          {!oneDay && <div className="form-card-3d">
            <div className="form-card-header">
              <div>
                <h2>{t('planner.step2Title')}</h2>
                <p>{t('planner.step2Desc')}</p>
              </div>
            </div>

            <div className="intent-selector-grid">
              {intents.map((item) => {
                const active = selectedIntents.includes(item.id)
                const IntentIcon = plannerIntentIcons[item.id as keyof typeof plannerIntentIcons]
                return (
                  <button
                    key={item.id}
                    type="button"
                    data-hue={categoryHue(item.id)}
                    className={`intent-btn-3d ${active ? 'intent-btn-active' : ''}`}
                    aria-pressed={active}
                    onClick={() => toggleIntent(item.id)}
                  >
                    <span className="intent-btn-glyph"><IntentIcon size={20} strokeWidth={1.8} aria-hidden="true" /></span>
                    <div className="intent-btn-info">
                      <strong>{item.label}</strong>
                      <small>{item.desc}</small>
                    </div>
                    {active && <Check size={18} strokeWidth={3} className="intent-check-icon" aria-hidden="true" />}
                  </button>
                )
              })}
            </div>
          </div>}
          <div id="planner-transport" className="form-card-3d scroll-mt-24">
            <div className="form-card-header">
              <div>
                <h2>{locale === 'en' ? 'Choose how to travel between stops' : 'Chọn cách di chuyển giữa các điểm'}</h2>
                <p>{locale === 'en' ? 'This mode is used to estimate route duration for each suggested itinerary.' : 'Phương tiện này được dùng để ước tính thời gian đi giữa các điểm trong từng tuyến gợi ý.'}</p>
              </div>
            </div>

            {chatContext && <div className="planner-step-chat-note">
              <span>{locale === 'en' ? 'Received from AI Chat' : 'Thông tin từ AI Chat'}</span>
              <strong>{transportModes.find((mode) => mode.id === transport)?.label ?? transport}</strong>
              <small>{locale === 'en' ? 'Change it here if needed.' : 'Có thể đổi trước khi tìm tuyến.'}</small>
            </div>}

            <div className="transport-mode-grid">
              {visibleTransportModes.map((mode) => (
                <button
                  key={mode.id}
                  type="button"
                  className={`transport-btn-3d ${transport === mode.id ? 'transport-active' : ''}`}
                  aria-pressed={transport === mode.id}
                  onClick={() => chooseTransport(mode.id)}
                >
                  <span className="transport-icon">{(() => {
                    const ModeIcon = transportIcons[mode.id as keyof typeof transportIcons]
                    return <ModeIcon size={20} strokeWidth={1.8} aria-hidden="true" />
                  })()}</span>
                  <div>
                    <strong>{mode.label}</strong>
                    <small>{mode.note}</small>
                  </div>
                </button>
              ))}
            </div>
            {trip.demo && !oneDay && <p className="routing-provider-note">{locale === 'en' ? 'Demo experiences and availability are simulated. Routes still come from the configured map routing API; ETAs are estimates, not live traffic.' : 'Trải nghiệm và tình trạng chỗ đang mô phỏng. Tuyến đường vẫn lấy từ API chỉ đường đã cấu hình; ETA là ước tính, không phải giao thông thời gian thực.'}</p>}
            {routingCapabilities && (
              <p className="routing-provider-note">
                {locale === 'en' ? 'Routing provider' : 'Nhà cung cấp tuyến đường'}: {transport === 'walking' && routingCapabilities.walking_network_version
                  ? 'Valhalla, © OpenStreetMap contributors' : routingCapabilities.provider}. {routingCapabilities.eta_is_realtime ? (locale === 'en' ? 'Live traffic ETA.' : 'ETA giao thông thời gian thực.') : (locale === 'en' ? 'ETAs are estimates, not live traffic.' : 'ETA là ước tính, không phải giao thông thời gian thực.')}
                {!routingCapabilities.configured && ` ${locale === 'en' ? 'Routing provider is not configured' : 'Chưa cấu hình nhà cung cấp tuyến đường'}`}
                {routingCapabilities.geocoding_configured === false && ` ${locale === 'en' ? `Geocoding provider/key unavailable (${routingCapabilities.geocoding_provider})` : `Nhà cung cấp/khóa geocoding chưa sẵn sàng (${routingCapabilities.geocoding_provider})`}`}
              </p>
            )}
          </div>
          <div id="planner-endpoints" className="form-card-3d scroll-mt-24">
            <div className="form-card-header">
              <div>
                <h2 ref={placesTitleRef} tabIndex={-1}>{locale === 'en' ? 'Set the route start, finish and stops' : 'Chọn điểm đi, điểm đến và điểm ghé'}</h2>
                <p>{oneDay
                  ? (locale === 'en' ? 'Start and finish define the route. The places you pick are always included.' : 'Điểm đi và điểm đến tạo khung tuyến. Các điểm bạn chọn luôn được đưa vào.')
                  : (locale === 'en' ? 'Start and finish define the route. Pinned places are included when the planner can fit them.' : 'Điểm đi và điểm đến tạo khung tuyến. Địa điểm được ghim sẽ được ưu tiên đưa vào nếu phù hợp thời gian.')}</p>
              </div>
            </div>

            <div className="planner-route-endpoint-flow" aria-label={locale === 'en' ? 'Route endpoints' : 'Hai đầu tuyến'}>
              <div><small>{locale === 'en' ? 'Start' : 'Điểm đi'}</small><strong>{originResolved?.formatted_address || pois.find((poi) => poi.id === originId)?.name || (originId && t('planner.pointUnknown')) || (originAddress.trim() || (chatContext?.originCity ? `${chatContext.originCity}, ${locale === 'en' ? 'choose exact point below' : 'chọn điểm cụ thể bên dưới'}` : oneDay ? t('planner.fromCenter') : (locale === 'en' ? 'Choose a start point' : 'Chưa chọn điểm đi')))}</strong>
                {chatContext?.routeStart && <small className="planner-route-source">{chatContext.routeStart.source === 'arrival_hub' ? (locale === 'en' ? 'AI Chat arrival hub' : 'Bến/sân bay từ AI Chat') : chatContext.routeStart.source === 'stay' ? (locale === 'en' ? 'AI Chat accommodation' : 'Chỗ ở từ AI Chat') : (locale === 'en' ? 'First Chat activity' : 'Hoạt động đầu từ AI Chat')}</small>}</div>
              <ArrowRight size={18} />
              <div><small>{locale === 'en' ? 'Finish' : 'Điểm đến'}</small><strong>{destinationResolved?.formatted_address || pois.find((poi) => poi.id === destinationId)?.name || (destinationId && t('planner.pointUnknown')) || (destinationAddress.trim() || (oneDay ? t('planner.backToStart') : locale === 'en' ? 'Choose a finish point' : 'Chưa chọn điểm đến'))}</strong>
                {chatContext?.routeEnd && <small className="planner-route-source">{chatContext.routeEnd.source === 'arrival_hub' ? (locale === 'en' ? 'AI Chat return hub' : 'Bến/sân bay về từ AI Chat') : chatContext.routeEnd.source === 'stay' ? (locale === 'en' ? 'AI Chat accommodation' : 'Chỗ ở từ AI Chat') : (locale === 'en' ? 'Last Chat activity' : 'Hoạt động cuối từ AI Chat')}</small>}</div>
            </div>

            {chatContext && <div className="planner-chat-route-stops">
              <div className="planner-chat-route-stops-heading">
                <div><strong>{locale === 'en' ? 'Stops from your AI Chat itinerary' : 'Danh sách điểm từ lịch trình AI Chat'}</strong></div>
                <span>{chatContext.routeStops.length} {locale === 'en' ? 'stops' : 'điểm ghé'}, {referenceNote(locale)}</span>
              </div>
              {chatContext.routeStops.length ? <ol>
                {chatContext.routeStops.map((stop, index) => <li key={`${stop.day}-${stop.placeId}-${index}`}>
                  <div className="planner-chat-route-stop-time"><span>{locale === 'en' ? `Day ${stop.day}` : `Ngày ${stop.day}`}{stop.date ? ` ${stop.date.split('-').reverse().slice(0, 2).join('/')}` : ''}</span><strong>{stop.startTime}</strong></div>
                  <div className="planner-chat-route-stop-main"><strong>{stop.name}</strong><small>{stop.durationMin} {locale === 'en' ? 'min' : 'phút'}, {referencePrice(stop.costVnd, stop.kind, locale, false)}</small></div>
                  {stop.rankPosition != null && <span className="planner-chat-route-rank">Ranker: {locale === 'en' ? `rank ${stop.rankPosition}/${stop.rankCandidateCount ?? '—'}` : `hạng ${stop.rankPosition}/${stop.rankCandidateCount ?? '—'}`}</span>}
                </li>)}
              </ol> : <p className="planner-chat-route-stops-empty">{locale === 'en' ? 'The current Chat itinerary has no stops to transfer.' : 'Lịch trình hiện tại trong AI Chat chưa có điểm ghé để chuyển.'}</p>}
              <small className="planner-chat-route-stops-note">{locale === 'en' ? 'These are the stops already planned in Chat. Ranked alternatives appear below after the route request.' : 'Đây là các điểm đã có trong Chat. Danh sách phương án xếp hạng sẽ hiện bên dưới sau khi Planner tính tuyến.'}</small>
            </div>}

            <div className="form-fields-grid-2">
              <div className="field-group-3d">
                <span>
                  {t('planner.originLabel')}
                </span>
                <select aria-label={locale === 'en' ? 'Start point' : 'Điểm xuất phát'} value={originId || endpointSelectValue(originResolved, 'origin')} onChange={(e) => chooseRoutePoint('origin', e.target.value)}>
                  <option value="">{t(oneDay ? 'planner.fromCenter' : 'planner.originDefault')}</option>
                  {originId && !pois.some((poi) => poi.id === originId) && <option value={originId}>{t('planner.pointUnknown')}</option>}
                  {chatContext && <optgroup label={locale === 'en' ? 'From AI Chat' : 'Điểm từ AI Chat'}>
                    {chatContext.routeStart && <option value="chat-route-endpoint">{chatContext.routeStart.name}, {locale === 'en' ? 'Chat route start' : 'điểm đi từ Chat'}</option>}
                    {chatContext.routeStops.map((stop) => <option key={`origin-${stop.placeId}`} value={`chat-stop:${stop.placeId}`}>
                      {stop.name}, {locale === 'en' ? `Day ${stop.day}, ${stop.startTime}` : `Ngày ${stop.day}, ${stop.startTime}`}
                    </option>)}
                  </optgroup>}
                  <optgroup label={locale === 'en' ? 'Other places' : 'Địa điểm khác'}>
                  {pois.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                  </optgroup>
                </select>
                <div className="address-resolve-row">
                  <input aria-label={locale === 'en' ? 'Start address' : 'Địa chỉ xuất phát'} value={originAddress} placeholder={locale === 'en' ? 'Or enter a street address' : 'Hoặc nhập địa chỉ'} onChange={(event) => {
                    setOriginAddress(event.target.value)
                    setOriginId('')
                    setOriginResolved(null)
                    setOriginGeocode(null)
                  }} />
                  <button type="button" className="btn-geocode" disabled={geocoding !== null} onClick={() => void resolveAddress('origin')}>
                    <Search size={14} /> {geocoding === 'origin' ? (locale === 'en' ? 'Searching…' : 'Đang tìm…') : (locale === 'en' ? 'Find' : 'Tìm')}
                  </button>
                </div>
                {originGeocode?.results.map((result) => (
                  <button type="button" className={`address-result-item ${originResolved?.place_id === result.place_id ? 'address-result-active' : ''}`} key={result.place_id || `${result.latitude},${result.longitude}`} onClick={() => setOriginResolved(result)}>
                    {result.formatted_address}
                  </button>
                ))}
                {originResolved && originGeocode && <small className="address-source-note">{originGeocode.provider}, {locale === 'en' ? 'age' : 'tuổi'} {originGeocode.age_seconds}s, {locale === 'en' ? 'valid until' : 'hạn'} {new Date(originGeocode.valid_until).toLocaleTimeString(locale === 'en' ? 'en-US' : 'vi-VN')}, <a href={originGeocode.source_uri} target="_blank" rel="noreferrer">{locale === 'en' ? 'source' : 'nguồn'}</a></small>}
              </div>

              <div className="field-group-3d">
                <span>
                  {t('planner.destinationLabel')}
                </span>
                <select aria-label={locale === 'en' ? 'End point' : 'Điểm kết thúc'} value={destinationId || endpointSelectValue(destinationResolved, 'destination')} onChange={(e) => chooseRoutePoint('destination', e.target.value)}>
                  <option value="">{t(oneDay ? 'planner.backToStart' : 'planner.destDefault')}</option>
                  {destinationId && !pois.some((poi) => poi.id === destinationId) && <option value={destinationId}>{t('planner.pointUnknown')}</option>}
                  {chatContext && <optgroup label={locale === 'en' ? 'From AI Chat' : 'Điểm từ AI Chat'}>
                    {chatContext.routeEnd && <option value="chat-route-endpoint">{chatContext.routeEnd.name}, {locale === 'en' ? 'Chat route finish' : 'điểm về từ Chat'}</option>}
                    {chatContext.routeStops.map((stop) => <option key={`destination-${stop.placeId}`} value={`chat-stop:${stop.placeId}`}>
                      {stop.name}, {locale === 'en' ? `Day ${stop.day}, ${stop.startTime}` : `Ngày ${stop.day}, ${stop.startTime}`}
                    </option>)}
                  </optgroup>}
                  <optgroup label={locale === 'en' ? 'Other places' : 'Địa điểm khác'}>
                  {pois.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                  </optgroup>
                </select>
                <div className="address-resolve-row">
                  <input aria-label={locale === 'en' ? 'End address' : 'Địa chỉ điểm về'} value={destinationAddress} placeholder={locale === 'en' ? 'Or enter a return address' : 'Hoặc nhập địa chỉ điểm về'} onChange={(event) => {
                    setDestinationAddress(event.target.value)
                    setDestinationId('')
                    setDestinationResolved(null)
                    setDestinationGeocode(null)
                  }} />
                  <button type="button" className="btn-geocode" disabled={geocoding !== null} onClick={() => void resolveAddress('destination')}>
                    <Search size={14} /> {geocoding === 'destination' ? (locale === 'en' ? 'Searching…' : 'Đang tìm…') : (locale === 'en' ? 'Find' : 'Tìm')}
                  </button>
                </div>
                {destinationGeocode?.results.map((result) => (
                  <button type="button" className={`address-result-item ${destinationResolved?.place_id === result.place_id ? 'address-result-active' : ''}`} key={result.place_id || `${result.latitude},${result.longitude}`} onClick={() => setDestinationResolved(result)}>
                    {result.formatted_address}
                  </button>
                ))}
                {destinationResolved && destinationGeocode && <small className="address-source-note">{destinationGeocode.provider}, {locale === 'en' ? 'age' : 'tuổi'} {destinationGeocode.age_seconds}s, {locale === 'en' ? 'valid until' : 'hạn'} {new Date(destinationGeocode.valid_until).toLocaleTimeString(locale === 'en' ? 'en-US' : 'vi-VN')}, <a href={destinationGeocode.source_uri} target="_blank" rel="noreferrer">{locale === 'en' ? 'source' : 'nguồn'}</a></small>}
              </div>
            </div>

            {(placeList === 'failed' || placeList === 'retrying') && <div className="form-alert-3d planner-list-failed">
              <p role="alert">{t(placeList === 'failed' ? 'planner.listFailed' : 'planner.listLoading')}</p>
              <button ref={reloadRef} type="button" className="btn-line btn-sm" aria-disabled={placeList === 'retrying'}
                onClick={() => { if (placeList === 'failed') { setError(''); setListTry((count) => count + 1) } }}>{t('planner.reloadList')}</button>
              {lockedPois.length > 0 && <button type="button" className="btn-line btn-sm"
                onClick={() => { setError(''); setLockedPois([]); reloadRef.current?.focus() }}>{t('planner.dropPicks', { count: lockedPois.length })}</button>}
            </div>}
            {chatContext ? (
              <div className="poi-lock-section">
                <div className="poi-lock-header">
                  <div className="poi-lock-title-col">
                    <span className="poi-lock-label">
                      {locale === 'en' ? 'Choose stops from your AI Chat itinerary' : 'Chọn điểm ghé từ lịch trình AI Chat'}
                      <span className="planner-stop-count">{chatContext.selectedRouteStopIds.length}/{chatContext.routeStops.length}</span>
                    </span>
                    <small>{locale === 'en' ? 'These options come from the itinerary above. Select the stops you want to keep.' : 'Danh sách lấy trực tiếp từ lịch trình AI Chat phía trên. Chọn các điểm bạn muốn giữ.'} {referenceHeading(locale)}.</small>
                  </div>
                  {chatContext.routeStops.length > 6 && (
                    <div className="poi-search-box-mini">
                      <Search size={14} />
                      <input placeholder={locale === 'en' ? 'Search Chat stops...' : 'Tìm điểm trong Chat...'} value={poiSearch}
                        onChange={(event) => setPoiSearch(event.target.value)} />
                    </div>
                  )}
                </div>
                <div className="poi-lock-cards-grid">
                  {filteredChatStops.map((stop, index) => {
                    const selected = chatContext.selectedRouteStopIds.includes(stop.placeId)
                    return <button key={`${stop.day}-${stop.placeId}-${index}`} type="button" aria-pressed={selected}
                      className={`poi-lock-card ${selected ? 'poi-locked-active' : ''}`} onClick={() => toggleChatRouteStop(stop.placeId)}>
                      <span className="poi-lock-status">{selected && <Check size={14} strokeWidth={3} aria-hidden="true" />}</span>
                      <div className="poi-lock-info">
                        <strong>{stop.name}</strong>
                        <small>{locale === 'en' ? `Day ${stop.day}, ${stop.startTime}` : `Ngày ${stop.day}, ${stop.startTime}`}, {stop.durationMin} {locale === 'en' ? 'min' : 'phút'}, {referencePrice(stop.costVnd, stop.kind, locale, false)}</small>
                      </div>
                      {stop.rankPosition != null && <span className="planner-chat-route-rank">{locale === 'en' ? `Rank ${stop.rankPosition}/${stop.rankCandidateCount ?? '—'}` : `Hạng ${stop.rankPosition}/${stop.rankCandidateCount ?? '—'}`}</span>}
                    </button>
                  })}
                  {!chatContext.routeStops.length && <p className="planner-poi-empty">{locale === 'en' ? 'No Chat stops are available to choose.' : 'AI Chat chưa chuyển qua điểm dừng nào.'}</p>}
                  {chatContext.routeStops.length > 0 && !filteredChatStops.length && <p className="planner-poi-empty">{locale === 'en' ? 'No Chat stops match this search.' : 'Không tìm thấy điểm Chat phù hợp.'}</p>}
                </div>
              </div>
            ) : (
              <div className="poi-lock-section">
                <div className="poi-lock-header">
                  <div className="poi-lock-title-col">
                    <span className="poi-lock-label">{locale === 'en' ? 'Places to include in the route' : 'Địa điểm muốn ghé trên tuyến'}
                      <span className="planner-stop-count">{pois.length ? usableLocks.length : lockedPois.length}{oneDay && `/${MAX_PICKED}`}</span>
                    </span>
                    <small>{oneDay ? t('planner.pickedDay') : locale === 'en' ? 'Choose optional stops. The route list will show which ones fit your time and budget.' : 'Chọn điểm ghé tùy chọn. Danh sách tuyến bên dưới sẽ cho biết điểm nào xếp được theo thời gian và ngân sách.'}</small>
                  </div>
                  {pois.length > 6 && <div className="poi-search-box-mini"><Search size={14} />
                    <input placeholder={t('planner.searchPoiPlaceholder')} value={poiSearch} onChange={(event) => setPoiSearch(event.target.value)} />
                  </div>}
                </div>
                {usableLocks.length > 0 && <div className="planner-picked">
                  {pois.filter((poi) => usableLocks.includes(poi.id)).map((poi) => <button key={poi.id} type="button" className="chip" onClick={() => toggleLockPoi(poi.id)}>
                    {poi.name} <X size={15} aria-hidden="true" /><span className="sr-only">{locale === 'en' ? 'Remove stop' : 'Bỏ địa điểm'}</span>
                  </button>)}
                </div>}
                <div className="poi-lock-cards-grid">
                  {filteredPois.slice(0, 8).map((poi) => {
                    const locked = lockedPois.includes(poi.id)
                    return <button key={poi.id} type="button" aria-pressed={locked} disabled={oneDay && !locked && usableLocks.length >= MAX_PICKED} className={`poi-lock-card ${locked ? 'poi-locked-active' : ''}`} onClick={() => toggleLockPoi(poi.id)}>
                      <span className="poi-lock-status">{locked && <Check size={14} strokeWidth={3} aria-hidden="true" />}</span>
                      <div className="poi-lock-info"><strong>{poi.name}</strong><small>{poi.address}</small></div>
                    </button>
                  })}
                  {placeList === 'loading' && !pois.length && <p className="planner-poi-empty">{t('planner.listLoading')}</p>}
                  {placeList === 'ready' && !pois.length && <p className="planner-poi-empty">{locale === 'en' ? 'No places are available for this area right now.' : 'Khu vực này hiện chưa có địa điểm nào.'}</p>}
                  {pois.length > 0 && filteredPois.length === 0 && <p className="planner-poi-empty">{locale === 'en' ? 'No places match this search.' : 'Không tìm thấy địa điểm phù hợp từ khóa.'}</p>}
                </div>
              </div>
            )}
          </div>

          {error && <div className="form-alert-3d" role="alert">{error}</div>}

          {/* Submit Row */}
          <div className="submit-action-card">
            <div className="submit-summary-text">
              <strong>
                {t('planner.submitSummary', { intents: oneDay ? trip.taste.likes.length : selectedIntents.length, group: groupSize })}
              </strong>
              <small>{t('planner.submitEngine')}</small>
            </div>
            <button className="btn-planner-submit" type="submit" disabled={loading || saving}>
              <span>{oneDay ? t(loading ? 'planner.suggesting' : 'planner.suggest') : loading ? (locale === 'en' ? 'Finding routes…' : 'Đang tìm tuyến…') : (locale === 'en' ? 'Find ranked routes' : 'Tìm tuyến đường phù hợp')}</span>
              <ArrowRight size={18} />
            </button>
          </div>
        </form>

        <aside className="planner-aside-3d">
          <div className="trip-plate">
            <h2>{chatContext?.destinationName ?? t('planner.previewMainTitle')}</h2>
            <dl>
              <div><dt>{t('planner.dateLabel')}</dt><dd>{date ? date.split('-').reverse().join('/') : (locale === 'en' ? 'Not chosen' : 'Chưa chọn')}</dd></div>
              <div><dt>{t('planner.previewDuration')}</dt><dd>{durationLabel}</dd></div>
              <div><dt>{t('planner.previewGroup')}</dt><dd>{t('planner.guestsUnit', { count: groupSize })}</dd></div>
              <div><dt>{t('planner.previewEst')}</dt><dd>{Math.floor(budget / groupSize).toLocaleString('vi-VN')} ₫ / {locale === 'en' ? 'person' : 'người'}</dd></div>
              <div><dt>{locale === 'en' ? 'Transport' : 'Di chuyển'}</dt><dd>{transportModes.find((m) => m.id === transport)?.label || transport}</dd></div>
              <div><dt>{t('planner.previewPriority')}</dt><dd>{oneDay ? tasteText : selectedIntents.flatMap((id) => intents.find((i) => i.id === id)?.label ?? []).join(', ') || t('planner.noIntentSelected')}</dd></div>
            </dl>
          </div>
          <h3>{t('planner.feasibilityTitle')}</h3>
          <p>{t('planner.feasibilityBody')}</p>
        </aside>
      </div>

      <section ref={suggestionsRef} id="planner-routes" className="planner-routes-section scroll-mt-24" aria-labelledby="planner-routes-title">
        {oneDay && <>
          <h2 ref={plansHeadingRef} tabIndex={-1} id="planner-routes-title">{t('planner.plansTitle')}</h2>
          <p role="status" className={loading || currentTop5 ? 'sr-only' : 'routes-lead'}>{loading && !currentTop5 ? t('planner.suggesting')
            : currentTop5 ? (locale === 'en' ? `${currentTop5.data.plans.length} plans` : `${currentTop5.data.plans.length} phương án`) : t('planner.plansEmpty')}</p>
          {currentTop5 && <M5Top5ComparisonPanel
            plans={currentTop5.data.plans}
            groupSize={currentTop5.request.group_size}
            notices={currentTop5.data.notices}
            infeasibilityReasons={currentTop5.data.infeasibility_reasons}
            selectedPlanId={mapped?.planId}
            busy={loading || saving}
            onSelectPlan={(plan) => setMapped({ planId: plan.plan_id })}
            onSelectStop={(plan, stop) => setMapped({ planId: plan.plan_id, stopId: stop.stop_id })}
            onSavePlan={(plan) => void savePlan(plan)}
            saveLabel={user ? undefined : locale === 'en' ? 'Sign in to save' : 'Đăng nhập để lưu lịch'}
            saveState={saveState}
          />}
          {mappedPlan && <section ref={mapRef} className="planner-map" aria-label={mapTitle}>
            <Suspense fallback={<div className="map-frame is-compact" />}>
              <MapAdapter compact showJourneyTracker={false} selectedId={mapped?.stopId} onSelect={(stopId) => setMapped({ planId: mappedPlan.plan_id, stopId })}
                mapFooterLabel={mapTitle}
                points={mappedPlan.stops.map((stop, index) => ({ id: stop.stop_id, placeId: stop.poi_id, name: stop.poi_name, category: stop.category,
                  latitude: stop.latitude, longitude: stop.longitude, number: index + 1 }))} />
            </Suspense>
          </section>}
        </>}
        {!oneDay && (currentSuggestions ? <SuggestionsPanel data={currentSuggestions} locale={locale} busy={loading}
          onChoose={(option) => void chooseSuggestion(option)} onCustomize={customizeSuggestion} /> : (
          <div className="planner-route-empty-state">
            <div className="planner-route-empty-copy">
              <h2 id="planner-routes-title">{locale === 'en' ? 'Your ranked routes will appear here' : 'Danh sách tuyến đường sẽ hiện ở đây'}</h2>
              <p>{locale === 'en' ? 'Choose a departure and finish point, then find feasible routes ranked by your time, group size, budget and interests.' : 'Chọn điểm đi và điểm đến, sau đó tìm các tuyến khả thi được xếp hạng theo thời gian, số người, ngân sách và sở thích.'}</p>
            </div>
          </div>
        ))}
      </section>
    </div>
  )
}
