/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#eef5ff',
          100: '#d9e8ff',
          500: '#3366ff',
          600: '#2651d9',
          700: '#1d3fab',
        },
      },
    },
  },
  plugins: [],
}
