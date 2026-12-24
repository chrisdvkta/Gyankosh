"use client";
import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BookMarked, CircleUserRound, History, Library, MessageCircleQuestion, Moon, Search, Shapes, Sun } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { setLocale, useI18n } from "@/lib/i18n";
import { setPref, useMounted, usePref } from "@/lib/prefs";
import { forgetProfile, useWho } from "@/lib/profile";
import { useConfig, useProfiles } from "@/lib/queries";
import { LOCALES } from "@/locales";
import { ProfilePicker } from "./ProfilePicker";
import RubberSegment from "./react-bits/RubberSegment";
import { StatusBanner } from "./StatusBanner";
import { Loading } from "./ui";

const NAV = [
  { href: "/", key: "nav.library", icon: Library, also: ["/collection", "/document"] },
  { href: "/search/", key: "nav.search", icon: Search, also: [] },
  { href: "/ask/", key: "nav.ask", icon: MessageCircleQuestion, also: [] },
  { href: "/topics/", key: "nav.topics", icon: Shapes, also: [] },
  { href: "/saved/", key: "nav.saved", icon: BookMarked, also: [] },
  { href: "/history/", key: "nav.history", icon: History, also: [] },
] as const;

function makeClient(): QueryClient {
  const client = new QueryClient({
    queryCache: new QueryCache({
      // These are only "not found" when the profile itself is gone: look again who exists.
      onError: (error, { queryKey }) => {
        if ((queryKey[0] === "saved" || queryKey[0] === "sessions") && error instanceof ApiError && error.code === "not_found") client.invalidateQueries({ queryKey: ["profiles"] });
      },
    }),
    defaultOptions: {
      // "always": the default pauses requests when the computer has no internet, but this server is local.
      queries: {
        networkMode: "always",
        staleTime: 5_000,
        refetchOnWindowFocus: false,
        retry: (count, error) => count < 1 && error instanceof ApiError && error.code === "offline",
      },
      mutations: { networkMode: "always" },
    },
  });
  return client;
}

const strip = (path: string) => path.replace(/\/+$/, "") || "/";

function ThemeButton() {
  const { t } = useI18n();
  const saved = usePref("theme");
  const dark = saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  }, [dark]);
  const Icon = dark ? Sun : Moon;
  return (
    <button type="button" aria-pressed={dark} aria-label={t("app.dark")} title={t("app.dark")} onClick={() => setPref("theme", dark ? "light" : "dark")} className="grid size-11 shrink-0 place-items-center rounded-lg hover:bg-sunk">
      <Icon aria-hidden className="size-5" />
    </button>
  );
}

function Controls() {
  const { t, locale } = useI18n();
  const who = useWho();
  const name = who === "guest" ? t("profile.guest_name") : (who?.name ?? "");
  return (
    <div className="flex min-w-0 items-center gap-1 lg:order-3 lg:mt-auto lg:flex-wrap lg:pt-6">
      {who && (
        <Link href="/profiles/" title={t("profile.switch")} aria-label={`${name}. ${t("profile.switch")}`} className="flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-lg px-2 hover:bg-sunk lg:w-full lg:justify-start">
          <CircleUserRound aria-hidden className="size-6 shrink-0" />
          <span className="hidden max-w-32 truncate sm:block lg:max-w-none">{name}</span>
        </Link>
      )}
      <RubberSegment
        aria-label={t("app.language")}
        items={Object.entries(LOCALES).map(([value, { name: label }]) => ({ value, label: <span lang={value}>{label}</span> }))}
        value={locale}
        onChange={setLocale}
        trackColor="var(--sunk)"
        thumbColor="var(--paper)"
        textColor="var(--ink)"
        activeTextColor="var(--ink)"
        className="[&_button]:opacity-100"
      />
      <ThemeButton />
    </div>
  );
}

function Frame({ children }: { children: ReactNode }) {
  const { t, locale } = useI18n();
  const path = strip(usePathname());
  const who = useWho();
  const config = useConfig().data;
  const profiles = useProfiles().data;

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  // The saved name may have been deleted in another browser or with the database.
  const gone = who !== null && who !== "guest" && profiles !== undefined && !profiles.some((profile) => profile.id === who.id);
  useEffect(() => {
    if (gone) forgetProfile();
  }, [gone]);

  return (
    <div className="lg:grid lg:min-h-dvh lg:grid-cols-[15rem_minmax(0,1fr)]">
      <a href="#main" className="sr-only z-30 rounded-lg bg-paper p-3 focus:not-sr-only focus:fixed focus:top-2 focus:left-2">{t("app.skip")}</a>
      <div className="contents lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:overflow-y-auto lg:border-r lg:border-line lg:bg-paper lg:p-4">
        <header className="sticky top-0 z-20 [@media(max-height:30rem)]:static flex items-center justify-between gap-2 border-b border-line bg-paper px-3 py-1.5 lg:contents">
          <Link href="/" className="flex min-h-11 min-w-0 items-center gap-2 rounded-lg font-display text-lg leading-tight font-bold lg:mb-4">
            {/* eslint-disable-next-line @next/next/no-img-element -- a small local SVG has nothing to optimise */}
            <img src="/icon.svg" alt={config?.app_name ? "" : t("nav.library")} className="size-9 shrink-0" />
            <span className="line-clamp-2 max-sm:sr-only">{config?.app_name}</span>
          </Link>
          <Controls />
        </header>
        <nav aria-label={t("nav.label")} className="fixed inset-x-0 bottom-0 z-20 flex border-t border-line bg-paper pb-[env(safe-area-inset-bottom)] lg:static lg:order-2 lg:flex-col lg:gap-1 lg:border-0">
          {NAV.map(({ href, key, icon: Icon, also }) => {
            const active = path === strip(href) || (also as readonly string[]).includes(path);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-14 min-w-0 flex-1 flex-col items-center justify-center text-xs hover:bg-sunk sm:text-sm lg:min-h-11 lg:flex-none lg:flex-row lg:justify-start lg:gap-3 lg:rounded-lg lg:px-3 lg:text-base ${active ? "bg-sunk font-semibold text-blue" : ""}`}
              >
                <Icon aria-hidden className="size-6 shrink-0 lg:size-5" />
                <span className="max-w-full truncate">{t(key)}</span>
              </Link>
            );
          })}
        </nav>
      </div>
      <div className="mx-auto flex w-full max-w-5xl min-w-0 flex-col px-4 pt-6 pb-24 sm:px-6 lg:min-h-dvh lg:px-10 lg:pt-8 lg:pb-6">
        <StatusBanner />
        <main id="main" tabIndex={-1} className="flex-1 outline-none!">
          {(who === null || gone) && path !== "/profiles" ? <ProfilePicker /> : <Suspense fallback={<Loading />}>{children}</Suspense>}
        </main>
        <footer className="mt-12 flex flex-wrap gap-x-4 text-base text-soft">
          {config && <span>{config.app_name} · {t("app.version", { v: config.version })}</span>}
          <a href="/licenses/index.txt" className="underline underline-offset-4">{t("app.licences")}</a>
        </footer>
      </div>
    </div>
  );
}

/**
 * Everything is drawn in the browser: language, theme and profile are only known there, and drawing the
 * page in the wrong language first would flicker.
 */
export function Shell({ children }: { children: ReactNode }) {
  const [client] = useState(makeClient);
  const mounted = useMounted();
  return <QueryClientProvider client={client}>{mounted && <Frame>{children}</Frame>}</QueryClientProvider>;
}
