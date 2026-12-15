/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        obsidian: '#161616',
        greyblack: '#161616',
        pearl: '#F2F1ED',
        accent: '#8A2BE2',
        surface: '#F4F6FC',
        white: '#F4F6FC',
        deepgreen: '#0F3D3A',
        cream: '#F5DABE',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        display: ['Space Grotesk', 'Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(22, 22, 22, 0.05), 0 4px 12px rgba(22, 22, 22, 0.03)',
        elevated: '0 8px 24px rgba(22, 22, 22, 0.12)',
      },
      borderRadius: {
        sm: '4px',
        md: '6px',
        lg: '10px',
        xl: '14px',
      },
    },
  },
  plugins: [],
}
