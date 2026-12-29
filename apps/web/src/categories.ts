import {
  BedDouble, Coffee, Drama, Landmark, LayoutGrid, Leaf, MapPin, Palette, ShoppingBag, Trees, Utensils,
  type LucideIcon,
} from 'lucide-react'

/** One icon per place category, shared by every list, filter and card. */
const ICONS: Record<string, LucideIcon> = {
  all: LayoutGrid,
  food: Utensils,
  'an-uong': Utensils,
  cafe: Coffee,
  coffee: Coffee,
  handicraft: Palette,
  culture: Landmark,
  heritage: Landmark,
  local_life: Landmark,
  'tham-quan': Landmark,
  sightseeing: Landmark,
  'giai-tri': Drama,
  entertainment: Drama,
  shopping: ShoppingBag,
  nature: Trees,
  relaxation: Leaf,
  'cho-o': BedDouble,
  accommodation: BedDouble,
}

export const categoryIcon = (slug: string): LucideIcon => ICONS[slug || 'all'] ?? MapPin
export const isKnownCategory = (slug: string) => slug in ICONS

/** Colour line per category (see `data-hue` in packages/shared/src/design.css). */
const HUES: Record<string, string> = {
  food: 'orange', 'an-uong': 'orange', cafe: 'gold', coffee: 'gold', handicraft: 'plum',
  culture: 'pink', heritage: 'pink', local_life: 'pink', 'tham-quan': 'pink', sightseeing: 'pink',
  'giai-tri': 'plum', entertainment: 'plum', shopping: 'gold', nature: 'green', relaxation: 'teal',
  'cho-o': 'cobalt', accommodation: 'cobalt',
}
export const categoryHue = (slug?: string | null): string => HUES[slug ?? ''] ?? 'cobalt'

/** Each area of the site runs on its own line. */
const SECTIONS: Record<string, string> = {
  explore: 'pink', experiences: 'pink', cuisine: 'orange', map: 'teal', 'vietnam-map': 'teal', places: 'green', 'map-3d': 'teal', directions: 'teal', routing: 'teal',
  guides: 'plum', modules: 'plum', provider: 'orange', compare: 'orange', history: 'green',
}
export const sectionHue = (path: string): string => SECTIONS[path.split('/')[1]] ?? 'cobalt'

/** District as travelers write it. The city-wide import appends "· ứng viên" (an internal status) to the name. */
export function areaLabel(raw?: string | null): string {
  const name = (raw ?? '').split(',')[0].replace(/\s*·\s*ứng viên$/i, '').trim()
  const urban = /^(?:quận|district|q\.?)\s*(1|3|4|5|10)$/i.exec(name)
  return urban ? `Quận ${urban[1]}` : name
}

/** One colour per landmark, the same on the home page and on the 3D map. */
export const landmarkHue: Record<string, string> = {
  bitexco: 'teal',
  landmark81: 'cobalt',
  dinhdoclap: 'green',
  nhathoducba: 'orange',
  chobenthanh: 'gold',
  nhahatthanhpho: 'plum',
  maris_phuquoc: 'cobalt',
  japandi_catcafe: 'gold',
}
