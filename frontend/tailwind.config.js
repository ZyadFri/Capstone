/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        primary: { 50: '#FBF0F1', 100: '#F1DCDF', 200: '#E0B7BE', 500: '#7A1B2E', 600: '#661523', 700: '#4E0F1C', 800: '#3B0B15', 900: '#2E0812' },
      },
      fontFamily: { sans: ['Inter', 'system-ui', 'sans-serif'], display: ['"Source Serif 4"', 'Georgia', 'serif'], mono: ['"JetBrains Mono"', 'monospace'] },
      borderRadius: { xs: '4px', DEFAULT: '9px', md: '9px', lg: '12px', xl: '18px', '2xl': '24px' },
      boxShadow: { xs: '0 1px 2px rgba(23,19,26,.05)', sm: '0 1px 3px rgba(23,19,26,.06)', md: '0 4px 12px -2px rgba(23,19,26,.08)', lg: '0 12px 32px -8px rgba(23,19,26,.14)' },
    },
  },
  plugins: [],
}
