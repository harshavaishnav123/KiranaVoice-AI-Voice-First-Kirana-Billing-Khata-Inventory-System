/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      keyframes: {
        flashGreen: {
          "0%": { backgroundColor: "#bbf7d0" },
          "100%": { backgroundColor: "#ffffff" },
        },
      },
      animation: {
        "flash-green": "flashGreen 1s ease-out",
      },
    },
  },
  plugins: [],
};
