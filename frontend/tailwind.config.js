/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: '#0A0F1C',
        panel: '#101826',
        edge: '#1C2A3A',
        ink: '#E5EEF8',
        dim: '#8CA3BF',
        mute: '#55677D',
        accent: '#22D3EE',
        pass: '#34D399',
        fail: '#F87171',
        warn: '#FBBF24',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      borderRadius: {
        md: '0.375rem',
      },
    },
  },
  plugins: [],
};
