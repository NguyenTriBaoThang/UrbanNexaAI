import type { POI } from '../../types'

export interface InteriorViewpoint {
  id: string
  label: string
  labelEn?: string
  position: [number, number, number]
  lookAt: [number, number, number]
  cutaway?: boolean
}

export interface InteriorWalkBounds {
  minX: number
  maxX: number
  minZ: number
  maxZ: number
  minY?: number
  maxY?: number
  floorY?: number
}

export interface InteriorCompanionCatConfig {
  id: string
  nameVi: string
  nameEn: string
  modelUrl: string
  initialPos: [number, number, number]
  initialYaw: number
  patrolPoints: Array<[number, number, number]>
  animationStyle: 'rigged' | 'split-parts'
  meowPitch?: number
  inspectDist?: number
}

export interface InteriorCatConfig {
  id?: string
  nameVi?: string
  nameEn?: string
  modelUrl: string
  initialPos: [number, number, number]
  initialYaw: number
  clampX: [number, number]
  clampZ: [number, number]
  patrolPoints: Array<[number, number, number]>
  obstacles: Array<{ x: number; z: number; r: number }>
  walkableMeshMatches: string[]
  companions?: InteriorCompanionCatConfig[]
}

export interface InteriorSceneConfig {
  key: 'hotel-sunset-town' | 'japandi-cat-cafe' | 'nha-tho-duc-ba'
  poiIdHint?: string
  landmarkId?: string
  titleVi: string
  titleEn: string
  subtitleVi: string
  subtitleEn: string
  badgeVi: string
  badgeEn: string
  modelUrl: string
  posterUrl?: string
  controlStyle: 'orbit-walk' | 'fps-cathedral'
  backgroundColor: number
  fog?: { color: number; density: number }
  sunPosition: [number, number, number]
  accentLightPosition: [number, number, number]
  walkBounds: InteriorWalkBounds
  viewpoints: InteriorViewpoint[]
  cutawayPrefixes?: string[]
  cutawayExactNames?: string[]
  windPrefixes?: Array<{ prefix: string; amplitude: number }>
  cat?: InteriorCatConfig
}

export const INTERIOR_SCENES: Record<InteriorSceneConfig['key'], InteriorSceneConfig> = {
  'hotel-sunset-town': {
    key: 'hotel-sunset-town',
    poiIdHint: 'poi-maris-hillside-phu-quoc',
    landmarkId: 'maris_phuquoc',
    titleVi: 'Bên trong Phòng Khách Sạn Biển — The Maris Sunset Town',
    titleEn: 'Inside Oceanfront Suite — The Maris Sunset Town',
    subtitleVi: 'Phòng nghỉ hướng biển Phú Quốc với đầu giường nỉ xanh ô liu, phòng tắm vách kính và ban công đón gió.',
    subtitleEn: 'Tropical ocean-view suite in Sunset Town, Phu Quoc with king bed, glass bath and sea balcony.',
    badgeVi: 'Nội thất 3D · Mở trần',
    badgeEn: '3D Interior · Cutaway',
    modelUrl: '/models_3d/interiors/hotel_room_web.glb',
    posterUrl: '/models_3d/interiors/hotel_poster.png',
    controlStyle: 'orbit-walk',
    backgroundColor: 0x9ecae8,
    sunPosition: [-6.0, 3.2, 1.5],
    accentLightPosition: [-0.75, 2.65, -1.75],
    walkBounds: { minX: -4.15, maxX: 2.85, minZ: -2.55, maxZ: 2.55, minY: 0.75, maxY: 2.65, floorY: 0 },
    viewpoints: [
      { id: 'balcony', label: 'Giường & Ban công', labelEn: 'Bed & Balcony', position: [1.65, 1.38, 1.45], lookAt: [-1.45, 1.05, -0.72], cutaway: false },
      { id: 'bathroom', label: 'Phòng tắm kính', labelEn: 'Glass Bathroom', position: [-2.35, 1.35, 1.42], lookAt: [1.05, 1.15, -1.05], cutaway: false },
      { id: 'chairs', label: 'Ban công biển', labelEn: 'Ocean Balcony', position: [-1.8, 1.32, 1.35], lookAt: [-3.55, 0.65, -0.15], cutaway: false },
      { id: 'cutaway', label: 'Mở trần (Tổng thể)', labelEn: 'Cutaway Floorplan', position: [0.35, 4.45, 4.85], lookAt: [0.0, 0.75, -0.4], cutaway: true },
    ],
    cutawayPrefixes: ['CEIL_'],
    cutawayExactNames: [
      'SHELL_wall_south_opposite',
      'BALC_ceiling_slab',
      'FURN_wall_tv_frame',
      'ENV_Ocean_Backdrop_Card',
    ],
    windPrefixes: [{ prefix: 'CURT_', amplitude: 0.018 }],
  },
  'japandi-cat-cafe': {
    key: 'japandi-cat-cafe',
    poiIdHint: 'poi-japandi-cat-cafe-saigon',
    landmarkId: 'japandi_catcafe',
    titleVi: 'Bên trong Quán Cà Phê Mèo Japandi',
    titleEn: 'Inside Japandi Cat Cafe Saigon',
    subtitleVi: 'Không gian gỗ sồi tối giản với 2 chú mèo 3D (Mèo Cam & Mèo Con Xám Trắng) — click sàn gọi mèo, vuốt ve hoặc bế ngắm 360°.',
    subtitleEn: 'Minimalist oakwood cat lounge with 2 interactive 3D cats (Ginger Cat & Grey-White Kitten) — call, pet, or inspect in 360°.',
    badgeVi: 'Nội thất 3D · 2 Mèo tương tác',
    badgeEn: '3D Interior · 2 Interactive Cats',
    modelUrl: '/models_3d/interiors/cat_cafe_room_web.glb',
    posterUrl: '/models_3d/interiors/catcafe_poster.png',
    controlStyle: 'orbit-walk',
    backgroundColor: 0xefeae0,
    sunPosition: [6.0, 3.2, 1.0],
    accentLightPosition: [-1.5, 2.7, 0.5],
    walkBounds: { minX: -2.72, maxX: 2.72, minZ: -4.25, maxZ: 4.35, minY: 0.75, maxY: 3.15, floorY: 0 },
    viewpoints: [
      { id: 'main', label: 'Toàn cảnh quán', labelEn: 'Main Lounge', position: [0.25, 1.62, 4.35], lookAt: [-0.15, 1.2, -1.25], cutaway: false },
      { id: 'playwall', label: 'Tường mèo & Bục gỗ', labelEn: 'Cat Play Wall', position: [1.65, 1.48, 2.55], lookAt: [-2.35, 1.2, 0.55], cutaway: false },
      { id: 'cattree', label: 'Cây mèo & Xích đu', labelEn: 'Cat Tree', position: [-1.85, 1.38, 3.2], lookAt: [0.35, 1.25, -0.25], cutaway: false },
      { id: 'lounge', label: 'Góc Lounge', labelEn: 'Cozy Corner', position: [-0.9, 1.45, -0.2], lookAt: [1.45, 0.85, -3.15], cutaway: false },
      { id: 'cutaway', label: 'Mở trần (Tổng thể)', labelEn: 'Cutaway Floorplan', position: [3.8, 6.2, 6.8], lookAt: [0.0, 0.85, -0.2], cutaway: true },
    ],
    cutawayPrefixes: ['CEIL_', 'PLANT_'],
    cutawayExactNames: ['SHELL_wall_front_cam'],
    windPrefixes: [{ prefix: 'PLANT_vine_', amplitude: 0.032 }],
    cat: {
      id: 'ginger',
      nameVi: 'Mèo Cam',
      nameEn: 'Ginger Cat',
      modelUrl: '/models_3d/interiors/ginger_cat_rigged_web.glb',
      initialPos: [-0.22, 0.0, 1.12],
      initialYaw: 0.35,
      clampX: [-2.62, 2.55],
      clampZ: [-4.05, 4.05],
      patrolPoints: [
        [-0.22, 0.0, 1.35],
        [1.25, 0.0, 0.85],
        [1.05, 0.0, -1.85],
        [-0.75, 0.0, -2.1],
        [-1.85, 0.24, 0.45],
      ],
      obstacles: [{ x: 0.0, z: -0.6, r: 0.62 }],
      walkableMeshMatches: ['SHELL_oak_floor', 'SHELL_left_platform', 'ramp', 'rug'],
      companions: [
        {
          id: 'kitten-grey',
          nameVi: 'Mèo Xám Trắng',
          nameEn: 'Grey-White Kitten',
          modelUrl: '/models_3d/interiors/kitten_grey_white_web.glb',
          initialPos: [0.58, 0.0, 1.48],
          initialYaw: -0.32,
          patrolPoints: [
            [0.58, 0.0, 1.48],
            [1.35, 0.0, -0.35],
            [0.75, 0.0, -2.35],
            [-0.95, 0.0, -1.55],
            [-0.65, 0.0, 1.95],
          ],
          animationStyle: 'split-parts',
          meowPitch: 1.38,
          inspectDist: 0.78,
        },
      ],
    },
  },
  'nha-tho-duc-ba': {
    key: 'nha-tho-duc-ba',
    landmarkId: 'nhathoducba',
    titleVi: 'Bên trong Nhà thờ Đức Bà Sài Gòn',
    titleEn: 'Inside Notre-Dame Cathedral of Saigon',
    subtitleVi: 'Bước vào gian giữa, cung thánh, tượng Đức Mẹ và vòm cung gạch đỏ kiến trúc Romanesque–Gothic.',
    subtitleEn: 'Step inside the main nave, sanctuary, Our Lady statue, and red-brick vaulted ceiling.',
    badgeVi: 'Nội thất 3D · Kiến trúc Di sản',
    badgeEn: '3D Interior · Heritage',
    modelUrl: '/models_3d/NhaThoDucBa_interior.glb',
    controlStyle: 'fps-cathedral',
    backgroundColor: 0x1a1614,
    fog: { color: 0x1f1916, density: 0.0045 },
    sunPosition: [12, 24, -10],
    accentLightPosition: [0, 10, -47],
    walkBounds: { minX: -9.8, maxX: 9.8, minZ: -50.2, maxZ: 1.5, floorY: 0 },
    viewpoints: [
      { id: 'nave', label: 'Gian giữa (Lối vào)', labelEn: 'Main Nave', position: [0, 1.8, -6], lookAt: [0, 3.2, -52] },
      { id: 'sanctuary', label: 'Cung thánh', labelEn: 'Sanctuary', position: [0, 1.9, -38], lookAt: [0, 4.5, -52.2] },
      { id: 'mary', label: 'Tượng Đức Mẹ', labelEn: 'Statue of Mary', position: [0, 2.8, -46.5], lookAt: [0, 3.6, -52.18] },
      { id: 'crucifix', label: 'Thánh giá & Vòm cung', labelEn: 'Crucifix & Vaults', position: [0, 3.5, -41], lookAt: [0, 9.1, -52.2] },
    ],
  },
}

export function getInteriorSceneByKey(key?: string | null): InteriorSceneConfig | null {
  if (!key) return null
  if (key in INTERIOR_SCENES) {
    return INTERIOR_SCENES[key as InteriorSceneConfig['key']]
  }
  return null
}

export function getInteriorSceneByLandmarkId(landmarkId?: string | null): InteriorSceneConfig | null {
  if (!landmarkId) return null
  for (const cfg of Object.values(INTERIOR_SCENES)) {
    if (cfg.landmarkId === landmarkId) return cfg
  }
  return null
}

export function resolveInteriorSceneForPOI(
  poi?: Pick<POI, 'id' | 'name' | 'details'> | null,
): InteriorSceneConfig | null {
  if (!poi) return null
  const rawInterior = poi.details?.interior_3d
  if (rawInterior && typeof rawInterior === 'object') {
    const sceneKey = (rawInterior as Record<string, unknown>).scene_key
    if (typeof sceneKey === 'string') {
      const matched = getInteriorSceneByKey(sceneKey)
      if (matched) return matched
    }
  }
  if (poi.id === 'poi-maris-hillside-phu-quoc') return INTERIOR_SCENES['hotel-sunset-town']
  if (poi.id === 'poi-japandi-cat-cafe-saigon') return INTERIOR_SCENES['japandi-cat-cafe']
  const low = (poi.name || '').toLowerCase()
  const isNotCafe = !['coffee', 'highlands', 'cà phê', 'ca phe', 'quán', 'cafe'].some((w) => low.includes(w))
  if (isNotCafe && (low.includes('nhà thờ đức bà') || low.includes('nha tho duc ba') || low.includes('notre dame') || low.includes('notre-dame'))) {
    return INTERIOR_SCENES['nha-tho-duc-ba']
  }
  if (low.includes('the maris apartment hillside') || low.includes('maris hillside')) {
    return INTERIOR_SCENES['hotel-sunset-town']
  }
  if (low.includes('japandi cat cafe')) {
    return INTERIOR_SCENES['japandi-cat-cafe']
  }
  return null
}
