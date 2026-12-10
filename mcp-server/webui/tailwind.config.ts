import type { Config } from 'tailwindcss';

export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      colors: {
        primary: {
          DEFAULT: '#f5f5f5',
          hover: '#e0e0e0',
        },
        'on-primary': '#222222',
        secondary: {
          DEFAULT: '#b4b96b',
          hover: '#c5ca7c',
        },
        surface: {
          DEFAULT: '#222222',
          raised: '#2a2a2a',
        },
        bg: '#121212',
        text: {
          DEFAULT: '#f5f5f5',
          secondary: '#8e9291',
        },
        border: '#2a2a2a',
        error: '#ff4d4d',
        warning: '#b3a24b',
        success: '#b3bb4b',
        info: '#4b9bb3',
        'input-bg': '#222930',
      },
      borderRadius: {
        input: '15px',
        card: '12px',
        button: '8px',
      },
    },
  },
  plugins: [],
} satisfies Config;