/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#080A12',
        surface: '#151B2A',
        violet: '#8B5CF6',
        electric: '#38BDF8',
        gain: '#22C55E',
        loss: '#EF4444',
        gold: '#EAB308'
      }
    }
  },
  plugins: []
}
