"use client";
import { useMemo } from "react";
import { DEFAULT_LOCALE, LOCALES, type Locale, type Messages } from "@/locales";
import { ApiError } from "./api";
import { translateServerText } from "./server-text";
import { setPref, useMounted, usePref } from "./prefs";

export type Key = keyof Messages;
type Vars = Record<string, string | number>;
type PluralKey = Key extends infer K ? (K extends `${infer Base}_other` ? Base : never) : never;

/** Only called in the browser: Node has a `navigator` too, and it reports the build machine's language. */
function detect(): Locale {
  for (const tag of navigator.languages ?? []) {
    const code = tag.split("-")[0];
    if (Object.hasOwn(LOCALES, code)) return code as Locale;
  }
  return DEFAULT_LOCALE;
}

export const setLocale = (locale: string) => setPref("lang", locale);

export function useI18n() {
  const saved = usePref("lang");
  const mounted = useMounted();
  const locale: Locale = saved && Object.hasOwn(LOCALES, saved) ? (saved as Locale) : mounted ? detect() : DEFAULT_LOCALE;
  return useMemo(() => {
    const { messages, intl, digits, server } = LOCALES[locale];
    const numbers = new Intl.NumberFormat(intl, { numberingSystem: digits });
    const plain = new Intl.NumberFormat(intl, { numberingSystem: digits, useGrouping: false });
    const plurals = new Intl.PluralRules(intl);
    const num = (value: number) => numbers.format(value);
    const fill = (text: string, vars?: Vars) =>
      text.replace(/\{(\w+)\}/g, (whole, name) => {
        const value = vars?.[name];
        return value === undefined ? whole : typeof value === "number" ? num(value) : value;
      });
    const t = (key: Key, vars?: Vars) => fill(messages[key], vars);
    return {
      locale,
      num,
      t,
      /** Plural form chosen by `n`; keys end in _one and _other. */
      tn: (key: PluralKey, n: number, vars?: Vars) => {
        const exact = `${key}_${plurals.select(n)}`;
        return fill(messages[(exact in messages ? exact : `${key}_other`) as Key], { n, ...vars });
      },
      /** For text that comes from plugins: use a translation if there is one, else what the plugin says. */
      maybe: (key: string, fallback: string) => (Object.hasOwn(messages, key) ? messages[key as Key] : fallback),
      /** A sentence written by the server, with the language it ended up in. */
      server: (message: string): { text: string; lang: string } => {
        const text = translateServerText(message, server, num);
        return text === null ? { text: message, lang: "en" } : { text, lang: locale };
      },
      date: (iso: string | null | undefined) => {
        const value = iso ? new Date(iso) : null;
        if (!value || Number.isNaN(value.getTime())) return "";
        // A bare date has no time zone; shifting it to local time could show the day before.
        const bare = iso!.length <= 10;
        const [year, month, day] = bare ? [value.getUTCFullYear(), value.getUTCMonth(), value.getUTCDate()] : [value.getFullYear(), value.getMonth(), value.getDate()];
        return fill(messages["date.format"], { year: plain.format(year), month: messages["date.months"].split(",")[month], day: plain.format(day) });
      },
      error: (error: unknown) => {
        const key = `error.${error instanceof ApiError ? error.code : "internal"}`;
        return Object.hasOwn(messages, key) ? messages[key as Key] : messages["error.internal"];
      },
    };
  }, [locale]);
}
export type I18n = ReturnType<typeof useI18n>;
