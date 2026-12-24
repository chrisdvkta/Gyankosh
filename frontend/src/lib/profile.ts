import { getPref, setPref, usePref } from "./prefs";
import type { Profile } from "./types";

// Three states: null (never asked), "guest" (chose to go on without a name), or a profile.
export type Who = { id: string; name: string } | "guest" | null;

function parse(raw: string | null): Who {
  if (raw === "guest") return "guest";
  if (!raw) return null;
  try {
    const value = JSON.parse(raw);
    return typeof value?.id === "string" && typeof value?.name === "string" ? value : null;
  } catch {
    return null;
  }
}

export const useWho = (): Who => parse(usePref("profile"));
export function useProfile() {
  const who = useWho();
  return who === "guest" ? null : who;
}
export function getProfileId(): string | null {
  const who = parse(getPref("profile"));
  return who && who !== "guest" ? who.id : null;
}
export const chooseProfile = (profile: Profile) => setPref("profile", JSON.stringify({ id: profile.id, name: profile.name }));
export const chooseGuest = () => setPref("profile", "guest");
export const forgetProfile = () => setPref("profile", null);
