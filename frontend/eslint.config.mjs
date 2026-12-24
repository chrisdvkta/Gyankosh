import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  // react-bits is copied from upstream and kept close to it; it writes refs while rendering.
  { files: ["src/components/react-bits/**"], rules: { "react-hooks/refs": "off", "react-hooks/set-state-in-effect": "off", "react-hooks/immutability": "off", "react-hooks/purity": "off" } },
  globalIgnores([".next/**", "out/**", "next-env.d.ts"]),
]);
