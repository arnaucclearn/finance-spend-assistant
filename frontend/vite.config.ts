import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const BACKEND_URL = "http://127.0.0.1:8000";

// The proxy sends the API calls to the backend, so the browser sees a single origin
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/ask": BACKEND_URL,
      "/summary": BACKEND_URL,
    },
  },
});
