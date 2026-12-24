import { amber, blue, blueFill, green, red, redFill, shape, slate, tokens } from '../../packages/shared/src/tailwind-palette.js'

const brand = { emerald: blue, teal: blue, cyan: blue, sky: blue, indigo: blue, violet: blue, purple: blue }
const brandFill = Object.fromEntries(Object.keys(brand).map((name) => [name, blueFill]))

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      ...shape,
      fontFamily: { sans: ['var(--nx-sans)'], display: ['var(--nx-sans)'], mono: ['var(--nx-mono)'] },
      colors: { ...tokens, slate, gray: slate, ...brand, green, amber, orange: amber, yellow: amber, rose: red, red, ink: 'var(--nx-ink)', paper: 'var(--nx-paper)' },
      backgroundColor: { ...brandFill, rose: redFill, red: redFill },
    },
  },
  plugins: [],
}
