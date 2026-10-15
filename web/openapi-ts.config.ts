import { defineConfig } from "@hey-api/openapi-ts";

/**
 * The web package's client for the routes Hub Core maps, generated from the document the host
 * emits.
 *
 * `openapi/hub.json` is written by `OpenApiDocumentTests` and checked in, so this runs with no
 * host, no secrets and no network.
 */
export default defineConfig({
  input: "./openapi/hub.json",
  output: {
    path: "src/api",
    postProcess: ["prettier"],
  },
  plugins: [
    {
      name: "@hey-api/client-fetch",
      // Where the client picks up the base URL and `throwOnError`. Applied by the generated client
      // itself, so no call can run before it is configured.
      runtimeConfigPath: "./src/api.config.ts",
    },
  ],
});
