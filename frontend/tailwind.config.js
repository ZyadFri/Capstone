/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        primary: { 50: '#f6f6f8', 100: '#eaeaec', 200: '#a9adb5', 500: '#7a1b2e', 600: '#7a1b2e', 700: '#3f444c', 800: '#25272c', 900: '#25272c' },
      },
      fontFamily: { sans: ['Inter', 'system-ui', 'sans-serif'], display: ['Inter', 'system-ui', 'sans-serif'], mono: ['"JetBrains Mono"', 'monospace'] },
      borderRadius: { xs: '4px', DEFAULT: '9px', md: '9px', lg: '12px', xl: '18px', '2xl': '24px' },
      boxShadow: { xs: '0 1px 2px rgba(23,19,26,.05)', sm: '0 1px 3px rgba(23,19,26,.06)', md: '0 4px 12px -2px rgba(23,19,26,.08)', lg: '0 12px 32px -8px rgba(23,19,26,.14)' },
    },
  },
  plugins: [],
}
