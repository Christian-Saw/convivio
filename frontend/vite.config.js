import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173 },
  build: {
    // On relève simplement le seuil d'avertissement (le code est déjà
    // découpé par route via React.lazy). Pas de manualChunks : éviter tout
    // problème d'ordre de chargement de React.
    chunkSizeWarningLimit: 900,
  },
});
