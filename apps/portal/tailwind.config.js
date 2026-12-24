import { amber, blue, blueFill, green, greenFill, red, redFill, shape, slate, tokens } from '../../packages/shared/src/tailwind-palette.js'

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      ...shape,
      fontFamily: { sans: ['var(--nx-sans)'], mono: ['var(--nx-mono)'] },
      // brand is the plate blue; emerald and green stay reserved for confirmed states.
      colors: { ...tokens, brand: blue, sky: blue, blue, indigo: blue, violet: blue, slate, gray: slate, emerald: green, green, teal: green, amber, orange: amber, yellow: amber, rose: red, red, ink: 'var(--nx-ink)' },
      backgroundColor: { brand: blueFill, sky: blueFill, blue: blueFill, indigo: blueFill, violet: blueFill, emerald: greenFill, green: greenFill, rose: redFill, red: redFill, white: 'var(--nx-sheet)' },
      boxShadow: { ...shape.boxShadow, card: 'none', pop: 'var(--nx-shadow)' },
    },
  },
  plugins: [],
}
