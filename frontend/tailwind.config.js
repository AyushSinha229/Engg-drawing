/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#08111f',
        panel: '#0d1729',
        signal: '#8bf18b',
        flare: '#ffad66',
        wire: '#7dd3fc'
      },
      boxShadow: {
        glow: '0 0 0 1px rgba(125, 211, 252, 0.12), 0 24px 60px rgba(8, 17, 31, 0.45)'
      },
      fontFamily: {
        sans: ['Space Grotesk', 'sans-serif'],
        mono: ['IBM Plex Mono', 'monospace']
      },
      animation: {
        drift: 'drift 8s ease-in-out infinite',
        rise: 'rise 900ms ease-out both'
      },
      keyframes: {
        drift: {
          '0%, 100%': { transform: 'translateY(0px)' },
          '50%': { transform: 'translateY(-10px)' }
        },
        rise: {
          '0%': { opacity: 0, transform: 'translateY(16px)' },
          '100%': { opacity: 1, transform: 'translateY(0)' }
        }
      }
    }
  },
  plugins: []
}
