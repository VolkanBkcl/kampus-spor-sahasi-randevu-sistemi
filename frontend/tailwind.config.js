/** Tailwind derleme ayarı — `npm run build:css` ile styles.css üretilir. */
module.exports = {
  content: ['./index.html', './app.js'],
  theme: {
    extend: {
      colors: {
        bordo: { 50: '#fbf3f5', 100: '#f5e1e6', 200: '#e9bcc7', 500: '#a33a55', 600: '#8c2742', 700: '#761d36', 800: '#5f172b', 900: '#4a1222' },
      },
      fontFamily: { sans: ['Inter', 'system-ui', 'Segoe UI', 'Roboto', 'sans-serif'] },
    },
  },
};
