import { PHASE_DEVELOPMENT_SERVER } from "next/constants.js";

// Production is a static export in `out/`, served by the Python backend on the same port as the API.
// `next dev` cannot proxy in export mode, so only the dev server forwards /api to the backend.
const API_URL = process.env.API_URL || "http://127.0.0.1:8000";

export default function config(phase) {
  if (phase === PHASE_DEVELOPMENT_SERVER) {
    return {
      agentRules: false, // do not write an AGENTS.md into the project
      experimental: { agentUpgrade: false },
      trailingSlash: true,
      skipTrailingSlashRedirect: true,
      compress: false, // gzip would hold back the streamed answer
      rewrites: async () => [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }],
    };
  }
  return { output: "export", trailingSlash: true, images: { unoptimized: true } };
}
