import { BedDouble, Coffee, Landmark, MapPin, Music, Utensils, type LucideIcon } from 'lucide-react'

const ICONS: Record<string, LucideIcon> = { cafe: Coffee, 'an-uong': Utensils, 'tham-quan': Landmark, 'cho-o': BedDouble, 'giai-tri': Music }

/** Ảnh Place; chưa có photo_url thì hiện biểu tượng theo loại. */
export default function PlaceThumb({ kind, photo, className = 'size-12 rounded-lg' }: {
  kind: string; photo?: string | null; className?: string
}) {
  if (photo) return <img src={photo} alt="" className={`${className} shrink-0 object-cover`} />
  const Icon = ICONS[kind] ?? MapPin
  return <div aria-hidden className={`${className} trip-thumb`}><Icon size={22} strokeWidth={1.8} /></div>
}
