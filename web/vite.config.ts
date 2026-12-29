import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // While developing, `npm run dev` serves the page and `jobradar serve` answers the API.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
