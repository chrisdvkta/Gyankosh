import en from "./en.json" with { type: "json" };
import ne from "./ne.json" with { type: "json" };
import neServer from "./server.ne.json" with { type: "json" };

export type Messages = typeof en;

// `server` translates sentences that the server writes in English; ones that are missing stay in English.
// To add a language: copy en.json, translate it, and add one line here.
// `intl` is the BCP 47 tag used for number grouping and plurals. `digits` is set by hand, and month names are in
// the JSON files, because Chrome has no data for some languages (Nepali is one) and falls back to English.
export const LOCALES = {
  en: { name: "English", intl: "en", digits: "latn", messages: en, server: {} },
  ne: { name: "नेपाली", intl: "ne-NP", digits: "deva", messages: ne, server: neServer },
} satisfies Record<string, { name: string; intl: string; digits: string; messages: Messages; server: Record<string, string> }>;

export type Locale = keyof typeof LOCALES;
export const DEFAULT_LOCALE: Locale = "en";
