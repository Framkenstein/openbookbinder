/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        obb: {
          bg: '#0B0C10',
          panel: '#14161D',
          surface: '#1C1F29',
          border: '#272B38',
          brass: '#E5A93C',
          brassDark: '#B88122',
          ivory: '#F5F1E8',
          muted: '#9AA0AC',
          emerald: '#38B884',
          coral: '#E06A5E',
        },
      },
      fontFamily: {
        serif: ['Georgia', 'Cambria', '"Times New Roman"', 'serif'],
        sans: ['Inter', 'system-ui', '-apple-system', '"Segoe UI"', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
