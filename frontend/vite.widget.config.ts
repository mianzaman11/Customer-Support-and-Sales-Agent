import { defineConfig } from "vite";

// Builds the website widget as one self-contained file: dist/widget.js
export default defineConfig({
  build: {
    outDir: "dist",
    emptyOutDir: false,
    lib: { entry: "widget/widget.ts", name: "SupportAgentWidget", formats: ["iife"], fileName: () => "widget.js" },
  },
});
