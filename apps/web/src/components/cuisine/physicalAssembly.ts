/**
 * Physically calibrated 2D assembly/disassembly choreography for RGBA dish layers.
 * Each layer scales and translates around its own visual center (cxPct, cyPct) so
 * collapsing p: 1 -> 0 physically flies every ingredient straight into the assembled
 * dish position before the micro match-cut settle — eliminating hollow crossfade feel.
 */

export interface LayerPhysicalPose {
  /** Measured visual center of the opaque pixels inside the 16:9 PNG (% of width/height). */
  cxPct: number
  cyPct: number
  /** Pose when fully assembled (p = 0), expressed in % of stage width/height. */
  assembledTxPct: number
  assembledTyPct: number
  assembledScale: number
  assembledRotateDeg: number
  /** Stagger window [start, end] inside progress p (0..1) for natural physical peel-off. */
  travelWindow: [number, number]
  /** Subtle extra vertical breathing in % when fully exploded (p = 1). */
  explodedTyPct?: number
}

export interface DishPhysicalConfig {
  /** Use exact 1:1 16:9 framing for assembledImage so bowl/dish aligns pixel-for-pixel. */
  matchExactFrame: boolean
  /** Progress range [start, end] where assembled photo blends smoothly with landed PNGs. */
  assembledBlendWindow: [number, number]
  /** Progress range [start, end] where exploded PNGs are already opaque during physical travel. */
  layersFadeInWindow: [number, number]
  layers: Record<string, LayerPhysicalPose>
}

export const DISH_PHYSICAL_CONFIGS: Record<string, DishPhysicalConfig> = {
  // Surgically calibrated to match `pho-bo-assembled.jpg` (bowl cx=50%, cy=52%, w=45%)
  // against the 5 RGBA PNGs (`broth`, `noodles`, `beef`, `herbs`, `spices`).
  'pho-bo': {
    matchExactFrame: true,
    // Assembled photo hands off quickly right as pieces start lifting (0.00 -> 0.16),
    // while the 5 PNGs are already aligned on top of the exact bowl and physically fly apart!
    assembledBlendWindow: [0.0, 0.18],
    layersFadeInWindow: [0.0, 0.1],
    layers: {
      spices: {
        cxPct: 50,
        cyPct: 12,
        assembledTxPct: -19.5,
        assembledTyPct: 58.5,
        assembledScale: 0.86,
        assembledRotateDeg: -14,
        travelWindow: [0.0, 0.82],
        explodedTyPct: -1.5,
      },
      herbs: {
        cxPct: 50,
        cyPct: 31,
        assembledTxPct: -1.2,
        assembledTyPct: 5.5,
        assembledScale: 1.34,
        assembledRotateDeg: -3,
        travelWindow: [0.05, 0.86],
        explodedTyPct: -0.6,
      },
      beef: {
        cxPct: 50,
        cyPct: 48,
        assembledTxPct: -0.4,
        assembledTyPct: 3.0,
        assembledScale: 1.54,
        assembledRotateDeg: 0,
        travelWindow: [0.09, 0.9],
        explodedTyPct: 0.0,
      },
      noodles: {
        cxPct: 50,
        cyPct: 61,
        assembledTxPct: -1.6,
        assembledTyPct: -3.5,
        assembledScale: 1.58,
        assembledRotateDeg: 2,
        travelWindow: [0.12, 0.94],
        explodedTyPct: 0.6,
      },
      broth: {
        cxPct: 50,
        cyPct: 80,
        assembledTxPct: 0.2,
        assembledTyPct: -27.5,
        assembledScale: 1.74,
        assembledRotateDeg: 0,
        travelWindow: [0.04, 0.92],
        explodedTyPct: 1.4,
      },
    },
  },

  // Calibrated to match `banh-mi-assembled.jpg` (floating loaf cx=50%, cy=50%, w=52%)
  // against the 5 RGBA PNGs (`top-crust`, `pickles`, `coldcuts`, `pate`, `bottom-crust`).
  'banh-mi': {
    matchExactFrame: true,
    assembledBlendWindow: [0.0, 0.16],
    layersFadeInWindow: [0.0, 0.08],
    layers: {
      'top-crust': {
        cxPct: 50,
        cyPct: 19,
        assembledTxPct: 0,
        assembledTyPct: 14.5,
        assembledScale: 1.32,
        assembledRotateDeg: -2,
        travelWindow: [0.0, 0.84],
        explodedTyPct: -1.2,
      },
      pickles: {
        cxPct: 50,
        cyPct: 38,
        assembledTxPct: 0,
        assembledTyPct: 10.0,
        assembledScale: 1.28,
        assembledRotateDeg: -2,
        travelWindow: [0.05, 0.88],
        explodedTyPct: -0.5,
      },
      coldcuts: {
        cxPct: 50,
        cyPct: 56,
        assembledTxPct: 0,
        assembledTyPct: 2.0,
        assembledScale: 1.3,
        assembledRotateDeg: -2,
        travelWindow: [0.09, 0.91],
        explodedTyPct: 0.0,
      },
      pate: {
        cxPct: 50,
        cyPct: 71,
        assembledTxPct: 0,
        assembledTyPct: -5.0,
        assembledScale: 1.3,
        assembledRotateDeg: -2,
        travelWindow: [0.12, 0.94],
        explodedTyPct: 0.6,
      },
      'bottom-crust': {
        cxPct: 50,
        cyPct: 83,
        assembledTxPct: 0,
        assembledTyPct: -12.0,
        assembledScale: 1.32,
        assembledRotateDeg: -2,
        travelWindow: [0.04, 0.9],
        explodedTyPct: 1.2,
      },
    },
  },

  // Calibrated to match `com-tam-assembled.jpg` (hero white plate cx=50%, cy=55%, w=52%)
  // against the 5 RGBA PNGs (`fish-sauce`, `pork-chop`, `cha-bi`, `scallion-oil`, `broken-rice`).
  // Exploded vertical offsets keep the grilled pork chop completely uncovered between egg/sauce and cha-bi.
  'com-tam': {
    matchExactFrame: true,
    assembledBlendWindow: [0.0, 0.18],
    layersFadeInWindow: [0.0, 0.1],
    layers: {
      'fish-sauce': {
        cxPct: 50,
        cyPct: 28,
        assembledTxPct: 4.5,
        assembledTyPct: 6.5,
        assembledScale: 0.88,
        assembledRotateDeg: -3,
        travelWindow: [0.0, 0.82],
        explodedTyPct: -11.5,
      },
      'pork-chop': {
        cxPct: 50,
        cyPct: 34,
        assembledTxPct: 7.0,
        assembledTyPct: 29.5,
        assembledScale: 1.22,
        assembledRotateDeg: 4,
        travelWindow: [0.06, 0.88],
        explodedTyPct: 4.0,
      },
      'cha-bi': {
        cxPct: 50,
        cyPct: 49,
        assembledTxPct: 0.5,
        assembledTyPct: 8.5,
        assembledScale: 0.66,
        assembledRotateDeg: -4,
        travelWindow: [0.1, 0.91],
        explodedTyPct: 6.5,
      },
      'scallion-oil': {
        cxPct: 50,
        cyPct: 68,
        assembledTxPct: -7.0,
        assembledTyPct: -21.5,
        assembledScale: 0.96,
        assembledRotateDeg: 0,
        travelWindow: [0.12, 0.94],
        explodedTyPct: 2.5,
      },
      'broken-rice': {
        cxPct: 50,
        cyPct: 81,
        assembledTxPct: 0,
        assembledTyPct: -26.0,
        assembledScale: 1.72,
        assembledRotateDeg: 0,
        travelWindow: [0.04, 0.92],
        explodedTyPct: 3.5,
      },
    },
  },

  // Calibrated to match `ca-phe-sua-da-assembled.jpg` (tall ribbed glass cx=45%, cy=55% & phin cx=64.5%, cy=59%)
  // against the 4 RGBA PNGs (`beans-lid`, `phin-drip`, `ice-splash`, `condensed-milk`).
  'ca-phe-sua-da': {
    matchExactFrame: true,
    assembledBlendWindow: [0.0, 0.18],
    layersFadeInWindow: [0.0, 0.1],
    layers: {
      'beans-lid': {
        cxPct: 50,
        cyPct: 17,
        assembledTxPct: 12.0,
        assembledTyPct: 29.0,
        assembledScale: 1.08,
        assembledRotateDeg: 6,
        travelWindow: [0.0, 0.84],
        explodedTyPct: -1.4,
      },
      'phin-drip': {
        cxPct: 50,
        cyPct: 46,
        assembledTxPct: 14.5,
        assembledTyPct: 14.0,
        assembledScale: 1.48,
        assembledRotateDeg: 0,
        travelWindow: [0.06, 0.88],
        explodedTyPct: -0.4,
      },
      'ice-splash': {
        cxPct: 50,
        cyPct: 62,
        assembledTxPct: -5.0,
        assembledTyPct: -26.0,
        assembledScale: 1.56,
        assembledRotateDeg: 0,
        travelWindow: [0.1, 0.92],
        explodedTyPct: 0.4,
      },
      'condensed-milk': {
        cxPct: 50,
        cyPct: 82,
        assembledTxPct: -5.0,
        assembledTyPct: -27.0,
        assembledScale: 2.32,
        assembledRotateDeg: 0,
        travelWindow: [0.04, 0.9],
        explodedTyPct: 1.2,
      },
    },
  },

  // Calibrated to match `bun-bo-hue-assembled.jpg` (blue-white bowl cx=50%, cy=51%, w=50%)
  // against the 4 RGBA PNGs (`bbh-herbs`, `bbh-toppings`, `bbh-noodles`, `bbh-broth`).
  'bun-bo-hue': {
    matchExactFrame: true,
    assembledBlendWindow: [0.0, 0.18],
    layersFadeInWindow: [0.0, 0.1],
    layers: {
      'bbh-herbs': {
        cxPct: 50,
        cyPct: 15,
        assembledTxPct: 6.0,
        assembledTyPct: 22.0,
        assembledScale: 1.56,
        assembledRotateDeg: -4,
        travelWindow: [0.0, 0.84],
        explodedTyPct: -1.4,
      },
      'bbh-toppings': {
        cxPct: 50,
        cyPct: 37,
        assembledTxPct: -2.5,
        assembledTyPct: 10.0,
        assembledScale: 2.02,
        assembledRotateDeg: -2,
        travelWindow: [0.08, 0.9],
        explodedTyPct: -0.3,
      },
      'bbh-noodles': {
        cxPct: 50,
        cyPct: 57,
        assembledTxPct: 0,
        assembledTyPct: -9.0,
        assembledScale: 1.92,
        assembledRotateDeg: 2,
        travelWindow: [0.11, 0.94],
        explodedTyPct: 0.5,
      },
      'bbh-broth': {
        cxPct: 50,
        cyPct: 82,
        assembledTxPct: 0,
        assembledTyPct: -31.0,
        assembledScale: 2.28,
        assembledRotateDeg: 0,
        travelWindow: [0.04, 0.92],
        explodedTyPct: 1.4,
      },
    },
  },

  // Calibrated to match `banh-xeo-assembled.jpg` (plate cx=42.5%, cy=51%, w=47% & herbs/dip cx=71%, cy=53%)
  // against the 3 RGBA PNGs (`bx-herbs`, `bx-filling`, `bx-crust`).
  'banh-xeo': {
    matchExactFrame: true,
    assembledBlendWindow: [0.0, 0.18],
    layersFadeInWindow: [0.0, 0.1],
    layers: {
      'bx-herbs': {
        cxPct: 50,
        cyPct: 20,
        assembledTxPct: 21.0,
        assembledTyPct: 33.0,
        assembledScale: 0.74,
        assembledRotateDeg: 5,
        travelWindow: [0.0, 0.84],
        explodedTyPct: -1.4,
      },
      'bx-filling': {
        cxPct: 50,
        cyPct: 49,
        assembledTxPct: -6.0,
        assembledTyPct: 5.0,
        assembledScale: 1.18,
        assembledRotateDeg: -5,
        travelWindow: [0.09, 0.9],
        explodedTyPct: 0.0,
      },
      'bx-crust': {
        cxPct: 50,
        cyPct: 78,
        assembledTxPct: -7.5,
        assembledTyPct: -27.0,
        assembledScale: 1.66,
        assembledRotateDeg: 0,
        travelWindow: [0.04, 0.92],
        explodedTyPct: 1.4,
      },
    },
  },

  // Calibrated to match `hu-tieu-assembled.jpg` (blue-white ceramic bowl cx=50%, cy=51.5%, w=51%)
  // against the 4 RGBA PNGs (`ht-aromatics`, `ht-toppings`, `ht-noodles`, `ht-broth`).
  'hu-tieu': {
    matchExactFrame: true,
    assembledBlendWindow: [0.0, 0.18],
    layersFadeInWindow: [0.0, 0.1],
    layers: {
      'ht-aromatics': {
        cxPct: 50,
        cyPct: 15,
        assembledTxPct: 4.0,
        assembledTyPct: 23.0,
        assembledScale: 1.2,
        assembledRotateDeg: -4,
        travelWindow: [0.0, 0.84],
        explodedTyPct: -1.4,
      },
      'ht-toppings': {
        cxPct: 50,
        cyPct: 37,
        assembledTxPct: 0,
        assembledTyPct: 10.0,
        assembledScale: 1.66,
        assembledRotateDeg: -2,
        travelWindow: [0.08, 0.9],
        explodedTyPct: -0.3,
      },
      'ht-noodles': {
        cxPct: 50,
        cyPct: 57,
        assembledTxPct: 0,
        assembledTyPct: -8.0,
        assembledScale: 1.9,
        assembledRotateDeg: 2,
        travelWindow: [0.11, 0.94],
        explodedTyPct: 0.5,
      },
      'ht-broth': {
        cxPct: 50,
        cyPct: 82,
        assembledTxPct: 0,
        assembledTyPct: -30.5,
        assembledScale: 2.38,
        assembledRotateDeg: 0,
        travelWindow: [0.04, 0.92],
        explodedTyPct: 1.4,
      },
    },
  },

  // Calibrated to match `oc-sai-gon-assembled.jpg` (dark stoneware plate cx=49.8%, cy=51%, w=50.5% & herbs/dip cx=78%, cy=68%)
  // against the 3 RGBA PNGs (`oc-herbs`, `oc-glaze`, `oc-shellfish`).
  'oc-sai-gon': {
    matchExactFrame: true,
    assembledBlendWindow: [0.0, 0.18],
    layersFadeInWindow: [0.0, 0.1],
    layers: {
      'oc-herbs': {
        cxPct: 50,
        cyPct: 20,
        assembledTxPct: 27.0,
        assembledTyPct: 48.0,
        assembledScale: 0.74,
        assembledRotateDeg: 4,
        travelWindow: [0.0, 0.84],
        explodedTyPct: -1.4,
      },
      'oc-glaze': {
        cxPct: 50,
        cyPct: 48,
        assembledTxPct: -2.0,
        assembledTyPct: 6.0,
        assembledScale: 1.12,
        assembledRotateDeg: -4,
        travelWindow: [0.09, 0.9],
        explodedTyPct: 0.0,
      },
      'oc-shellfish': {
        cxPct: 50,
        cyPct: 78,
        assembledTxPct: -0.2,
        assembledTyPct: -27.0,
        assembledScale: 1.88,
        assembledRotateDeg: 0,
        travelWindow: [0.04, 0.92],
        explodedTyPct: 1.4,
      },
    },
  },
}
