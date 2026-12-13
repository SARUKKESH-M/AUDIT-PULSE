/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        cream: '#f5f1ea',
        navy: '#1a2332',
        amber: '#d97706',
        pass: '#16a34a',
        fail: '#dc2626',
        error: '#ea580c',
        paper: '#ffffff',
        edge: '#e4e0d8',
        muted: '#52525b',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
