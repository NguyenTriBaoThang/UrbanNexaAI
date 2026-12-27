import * as THREE from 'three'

export interface InteriorWindUniforms {
  uTime: { value: number }
  uWindStrength: { value: number }
}

export function createWindUniforms(): InteriorWindUniforms {
  return {
    uTime: { value: 0 },
    uWindStrength: { value: 1.0 },
  }
}

/**
 * Injects gentle sinusoidal wind sway into MeshStandardMaterial while preserving PBR maps.
 * Used for sheer/olive curtains (hotel room) and hanging vines (Japandi cat cafe).
 */
export function injectWindVertexShader(
  material: THREE.Material | THREE.Material[],
  uniforms: InteriorWindUniforms,
  amplitude = 0.025,
): void {
  const mats = Array.isArray(material) ? material : [material]
  for (const mat of mats) {
    if (!mat || mat.userData._windInjected) continue
    mat.userData._windInjected = true
    mat.onBeforeCompile = (shader) => {
      shader.uniforms.uTime = uniforms.uTime
      shader.uniforms.uWindStrength = uniforms.uWindStrength
      shader.uniforms.uAmp = { value: amplitude }

      shader.vertexShader = shader.vertexShader.replace(
        '#include <common>',
        `#include <common>
         uniform float uTime;
         uniform float uWindStrength;
         uniform float uAmp;`,
      )
      shader.vertexShader = shader.vertexShader.replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
         float swayWave = sin(position.y * 4.5 + position.x * 3.0 + uTime * 2.2) * uAmp * uWindStrength;
         float swayZ = cos(position.y * 3.2 + uTime * 1.7) * uAmp * 0.6 * uWindStrength;
         transformed.x += swayWave;
         transformed.z += swayZ;`,
      )
    }
    mat.needsUpdate = true
  }
}

export type InteriorLightingPresetId = 'daylight' | 'sunset' | 'night'

export interface InteriorLightingPreset {
  id: InteriorLightingPresetId
  labelVi: string
  labelEn: string
  exposure: number
  sunIntensity: number
  sunColor: number
  hemiIntensity: number
  accentIntensity: number
  envIntensity: number
  bgOverride?: number
}

export const INTERIOR_LIGHTING_PRESETS: Record<InteriorLightingPresetId, InteriorLightingPreset> = {
  daylight: {
    id: 'daylight',
    labelVi: 'Ban ngày',
    labelEn: 'Daylight',
    exposure: 1.08,
    sunIntensity: 1.55,
    sunColor: 0xfff8ea,
    hemiIntensity: 0.9,
    accentIntensity: 2.0,
    envIntensity: 0.65,
  },
  sunset: {
    id: 'sunset',
    labelVi: 'Hoàng hôn',
    labelEn: 'Sunset',
    exposure: 1.02,
    sunIntensity: 1.85,
    sunColor: 0xffc88a,
    hemiIntensity: 0.65,
    accentIntensity: 3.0,
    envIntensity: 0.52,
    bgOverride: 0xe6a979,
  },
  night: {
    id: 'night',
    labelVi: 'Buổi tối',
    labelEn: 'Cozy Night',
    exposure: 0.78,
    sunIntensity: 0.32,
    sunColor: 0x8fb2e8,
    hemiIntensity: 0.38,
    accentIntensity: 4.2,
    envIntensity: 0.3,
    bgOverride: 0x182132,
  },
}
