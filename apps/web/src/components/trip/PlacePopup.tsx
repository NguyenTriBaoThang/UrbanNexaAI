import { useState } from 'react'
import { Link } from 'react-router-dom'
import { type Place } from '../../api/trips'
import { useTranslation } from '../../i18n'
import LocationConditions from './LocationConditions'
import PlaceCard from './PlaceCard'

export default function PlacePopup({ place, date, pinned }: { place: Place; date: string | null; pinned: boolean }) {
  const en = useTranslation().locale === 'en'
  const [weather, setWeather] = useState(false)
  return (
    <PlaceCard key={place.id} place={place} date={date}>
      {pinned && <p>{en ? 'Kept in the itinerary' : 'Đã ghim trong lịch'}</p>}
      <div className="stop-more">
        {place.poi_id && <Link className="link-btn" to={`/places/${encodeURIComponent(place.poi_id)}`}>{en ? 'About this place' : 'Xem trang địa điểm'}</Link>}
        <details onToggle={(event) => setWeather(event.currentTarget.open)}>
          <summary className="link-btn cursor-pointer">{en ? 'Weather and air quality now' : 'Thời tiết và không khí lúc này'}</summary>
          {weather && <LocationConditions latitude={place.lat} longitude={place.lon} />}
        </details>
      </div>
    </PlaceCard>
  )
}
