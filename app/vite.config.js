import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";
// Tauri expects the dev server on 1420 and uses $TAURI_* env vars to pin it.
export default defineConfig({
    plugins: [react()],
    clearScreen: false,
    server: {
        port: 1420,
        strictPort: true,
        host: "127.0.0.1",
    },
    envPrefix: ["VITE_", "TAURI_"],
    build: {
        target: "es2022",
        sourcemap: !!process.env.TAURI_DEBUG,
        minify: !process.env.TAURI_DEBUG ? "esbuild" : false,
    },
    resolve: {
        alias: { "@": path.resolve(__dirname, "./src") },
    },
});
