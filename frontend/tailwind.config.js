/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        shell: '#080d19',
        panel: '#10192a',
        panel2: '#151f31',
        muted: '#8995ac',
        cyan: '#49d7c4',
      },
      fontFamily: { sans: ['Inter', 'Segoe UI', 'Arial', 'sans-serif'] },
      boxShadow: { glow: '0 0 32px rgba(73, 215, 196, 0.12)' },
    },
  },
  plugins: [],
};
