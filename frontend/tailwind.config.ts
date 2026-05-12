import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        primary: "#7B8CDE",
        surface: "#161b22",
        base: "#0d1117",
      },
    },
  },
  plugins: [],
};

export default config;
