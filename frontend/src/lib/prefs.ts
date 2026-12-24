import { useSyncExternalStore } from "react";

// Small per-browser settings. Storage can be blocked, so a copy is kept in memory.
export type PrefKey = "lang" | "theme" | "profile" | "adminToken";

const memory = new Map<PrefKey, string | null>();
const listeners = new Set<() => void>();
const PREFIX = "library.";

// The admin token must not outlive the browser tab on a shared computer.
const storage = (key: PrefKey) => (key === "adminToken" ? window.sessionStorage : window.localStorage);

export function getPref(key: PrefKey): string | null {
  if (typeof window === "undefined") return null;
  if (!memory.has(key)) {
    let value: string | null = null;
    try {
      value = storage(key).getItem(PREFIX + key);
    } catch {}
    memory.set(key, value);
  }
  return memory.get(key) ?? null;
}

export function setPref(key: PrefKey, value: string | null) {
  memory.set(key, value);
  try {
    if (value === null) storage(key).removeItem(PREFIX + key);
    else storage(key).setItem(PREFIX + key, value);
  } catch {}
  listeners.forEach((notify) => notify());
}

function onStorage(event: StorageEvent) {
  if (event.key !== null && !event.key.startsWith(PREFIX)) return;
  memory.clear();
  listeners.forEach((notify) => notify());
}

function subscribe(notify: () => void) {
  if (!listeners.size) window.addEventListener("storage", onStorage);
  listeners.add(notify);
  return () => {
    listeners.delete(notify);
    if (!listeners.size) window.removeEventListener("storage", onStorage);
  };
}

export function usePref(key: PrefKey): string | null {
  return useSyncExternalStore(subscribe, () => getPref(key), () => null);
}

const never = () => () => {};
/** False while rendering the static HTML, true in the browser. */
export const useMounted = () => useSyncExternalStore(never, () => true, () => false);
