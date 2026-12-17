/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: { DEFAULT: '#0b2545', 50: '#f0f5fb', 100: '#dbe7f5', 600: '#1b4a7a', 700: '#13315c', 800: '#0f2a52', 900: '#0b2545' },
        teal: { DEFAULT: '#0d9488', 50: '#effaf8', 100: '#ccfbf1', 600: '#0d9488', 700: '#0f766e' },
      },
      boxShadow: { card: '0 1px 2px rgba(15,23,42,0.06), 0 1px 3px rgba(15,23,42,0.08)' },
      borderRadius: { xl: '0.75rem', '2xl': '1rem' },
    },
  },
  plugins: [],
}
