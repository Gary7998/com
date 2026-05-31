/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        surface: {
          DEFAULT: "#171a21",
          secondary: "#1f2430",
          border: "#2a2f3a",
        },
        primary: "#5b8cff",
        success: "#35c759",
        warning: "#ffcc00",
        danger: "#ff453a",
      },
      textColor: {
        primary: "#f4f6fa",
        secondary: "#a8b0bd",
        muted: "#6f7887",
      },
    },
  },
  plugins: [],
};
