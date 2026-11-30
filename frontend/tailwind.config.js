/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        agri: {
          green: {
            50: '#f0fdf4',
            100: '#dcfce7',
            200: '#bbf7d0',
            300: '#86efac',
            400: '#4ade80',
            500: '#22c55e',
            600: '#16a34a',
            700: '#15803d',
            800: '#166534',
            900: '#14532d',
            950: '#072a15',
          },
          cream: {
            50: '#fefdf8',
            100: '#fdf9e8',
            200: '#faf0c8',
            300: '#f5e4a0',
          },
          earth: {
            500: '#92400e',
            600: '#78350f',
          },
        },
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'orb-idle': 'orb-idle 4s ease-in-out infinite',
        'orb-listening': 'orb-listening 1.5s ease-in-out infinite',
        'orb-thinking': 'orb-thinking 1s linear infinite',
        'orb-speaking': 'orb-speaking 0.8s ease-in-out infinite',
      },
      keyframes: {
        'orb-idle': {
          '0%, 100%': { transform: 'scale(1)', opacity: '0.7' },
          '50%': { transform: 'scale(1.05)', opacity: '0.9' },
        },
        'orb-listening': {
          '0%, 100%': { transform: 'scale(1)', boxShadow: '0 0 20px rgba(34, 197, 94, 0.3)' },
          '50%': { transform: 'scale(1.1)', boxShadow: '0 0 40px rgba(34, 197, 94, 0.6)' },
        },
        'orb-thinking': {
          '0%': { transform: 'rotate(0deg)' },
          '100%': { transform: 'rotate(360deg)' },
        },
        'orb-speaking': {
          '0%, 100%': { transform: 'scale(1)' },
          '25%': { transform: 'scale(1.15)' },
          '75%': { transform: 'scale(0.95)' },
        },
      },
    },
  },
  plugins: [],
};
