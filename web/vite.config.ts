import { defineConfig } from "vite";
import brand from "../src/receipt_reader/brand.json";

// The built files are served by the Python app from its package folder.
export default defineConfig({
  base: "/static/",
  plugins: [
    {
      name: "brand",
      transformIndexHtml: {
        order: "pre",
        handler: (html) => html.replaceAll("%NAME%", brand.name).replaceAll("%TAGLINE%", brand.tagline),
      },
    },
  ],
  build: {
    outDir: "../src/receipt_reader/static",
    emptyOutDir: true,
    assetsInlineLimit: 0, // the page's security policy does not allow inline data
    chunkSizeWarningLimit: 900,
  },
  server: { proxy: { "/v1": "http://127.0.0.1:8000", "/samples": "http://127.0.0.1:8000" } },
});
