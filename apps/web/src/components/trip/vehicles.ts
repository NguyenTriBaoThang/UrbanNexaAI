import { Car, Footprints, Motorbike } from 'lucide-react'

export const VEHICLES = [
  { id: 'motorcycle', Icon: Motorbike, vi: 'Xe máy', en: 'Motorbike' },
  { id: 'car', Icon: Car, vi: 'Ô tô', en: 'Car' },
  { id: 'walking', Icon: Footprints, vi: 'Đi bộ', en: 'Walk' },
] as const
