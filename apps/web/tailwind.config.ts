import type { Config } from "tailwindcss";

// 配色对齐参考 HTML 与 design.md §6.3（深青绿品牌色 + 浅色专业后台风）
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#f6f7f9",
        panel: "#ffffff",
        "panel-soft": "#f1f5f8",
        border: "#d8dee6",
        text: "#1d2939",
        muted: "#667085",
        brand: {
          DEFAULT: "#23675f",
          strong: "#174f49",
        },
        sidebar: "#102a2f",
        danger: "#b42318",
        good: "#027a48",
        warning: "#936a00",
        info: "#155eef",
      },
    },
  },
  plugins: [],
};

export default config;
