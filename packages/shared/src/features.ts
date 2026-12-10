/**
 * Frontend/shared M1-M5 feature-flag defaults and evaluation helpers (M0-30).
 * Keeps unstable sub-features safely gated while allowing full cross-module demos.
 */

export type FeatureFlagKey =
  | 'feature_m1_enabled'
  | 'feature_m2_enabled'
  | 'feature_m3_enabled'
  | 'feature_m4_enabled'
  | 'feature_m5_enabled'
  | 'feature_m1_h3_experimental'
  | 'feature_m2_matrix_v2'
  | 'feature_m3_rag_streaming'
  | 'feature_m4_geoviz_3d_tiles'
  | 'feature_m5_b2b_quotes_live'
  | 'enable_bootstrap_ranker'

export type FeatureFlagMap = Record<FeatureFlagKey, boolean>

export const DEFAULT_FEATURE_FLAGS: FeatureFlagMap = {
  feature_m1_enabled: true,
  feature_m2_enabled: true,
  feature_m3_enabled: true,
  feature_m4_enabled: true,
  feature_m5_enabled: true,
  feature_m1_h3_experimental: false,
  feature_m2_matrix_v2: false,
  feature_m3_rag_streaming: true,
  feature_m4_geoviz_3d_tiles: false,
  feature_m5_b2b_quotes_live: false,
  enable_bootstrap_ranker: false,
}

export function resolveFeatureFlags(overrides?: Partial<Record<string, boolean>> | null): FeatureFlagMap {
  return {
    ...DEFAULT_FEATURE_FLAGS,
    ...(overrides ?? {}),
  } as FeatureFlagMap
}

export function isFeatureEnabled(
  flags: Partial<Record<string, boolean>> | undefined | null,
  key: FeatureFlagKey,
): boolean {
  if (!flags || !(key in flags)) return DEFAULT_FEATURE_FLAGS[key]
  return Boolean(flags[key])
}
