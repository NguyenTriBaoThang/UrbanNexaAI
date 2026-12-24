// Tailwind colour names mapped onto the theme-aware palettes in design.css.
const steps = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]
const scale = (name) => Object.fromEntries(steps.map((s) => [s, `var(--${name}-${s})`]))
// White labels sit on these steps, so as fills they must not lighten in the dark theme.
const fill = { 600: 'var(--nx-plate)', 700: 'var(--nx-plate)', 800: 'var(--nx-plate-deep)' }

export const slate = scale('slate')
export const blue = scale('blue')
export const green = scale('green')
export const amber = scale('amber')
export const red = scale('red')
export const blueFill = { ...blue, ...fill }
export const greenFill = { ...green, 600: '#0f6b45', 700: '#0b5637', 800: '#08422a' }
export const redFill = { ...red, 500: '#b3261e', 600: '#b3261e', 700: '#8f1d17' }

// One corner scale, no text under 13px, flat surfaces.
const control = 'var(--nx-control)', panel = 'var(--nx-radius)'
export const shape = {
  borderRadius: { DEFAULT: control, sm: control, md: control, lg: control, xl: panel, '2xl': panel, '3xl': panel },
  fontSize: { xs: ['13px', '1.45'], sm: ['14px', '1.5'] },
  boxShadow: { sm: 'none', DEFAULT: 'none', md: 'none', lg: 'var(--nx-shadow)', xl: 'var(--nx-shadow)', '2xl': 'var(--nx-shadow)' },
}

// Role names, for surfaces that must follow the theme.
export const tokens = Object.fromEntries(
  ['paper', 'sheet', 'line', 'field', 'muted', 'accent', 'plate', 'plate-ink', 'plate-deep', 'mark', 'mark-ink', 'ok', 'warn', 'bad'].map((name) => [name, `var(--nx-${name})`]),
)
