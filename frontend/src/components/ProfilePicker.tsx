"use client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { chooseGuest, chooseProfile, forgetProfile, useWho } from "@/lib/profile";
import { useProfiles } from "@/lib/queries";
import { initial } from "@/lib/text";
import type { Profile } from "@/lib/types";
import { button, card, DeleteButton, ErrorNote, Field, field, Loading, PageHead } from "./ui";

export function ProfilePicker({ onPicked }: { onPicked?: () => void }) {
  const i18n = useI18n();
  const { t } = i18n;
  const client = useQueryClient();
  const who = useWho();
  const profiles = useProfiles();
  const [name, setName] = useState("");

  const pick = (profile: Profile | null) => {
    if (profile) chooseProfile(profile);
    else chooseGuest();
    onPicked?.();
  };
  const create = useMutation({
    mutationFn: (value: string) => api.createProfile(value),
    onSuccess: async (profile) => {
      // The list must know the new name first, or it would look like a deleted one.
      await client.cancelQueries({ queryKey: ["profiles"] });
      client.setQueryData<Profile[]>(["profiles"], (list) => [...(list ?? []), profile]);
      setName("");
      pick(profile);
    },
  });
  const remove = async (profile: Profile) => {
    try {
      await api.deleteProfile(profile.id);
    } finally {
      await client.invalidateQueries({ queryKey: ["profiles"] });
    }
  };

  return (
    <div className="max-w-2xl">
      <PageHead title={t("profile.title")} lead={t("profile.lead")} />
      {profiles.isPending && <Loading />}
      {profiles.isError && <ErrorNote error={profiles.error} onRetry={() => profiles.refetch()} />}
      {profiles.data && profiles.data.length > 0 && (
        <ul className="mb-6 grid gap-3 sm:grid-cols-2">
          {profiles.data.map((profile) => {
            const current = who !== null && who !== "guest" && who.id === profile.id;
            return (
              <li key={profile.id} className={`${card} flex items-center gap-1 pr-1`}>
                <button type="button" aria-pressed={current} onClick={() => pick(profile)} className="flex min-h-16 min-w-0 flex-1 items-center gap-3 rounded-xl p-3 text-left hover:bg-sunk">
                  <span aria-hidden className={`grid size-11 shrink-0 place-items-center rounded-full font-display text-xl font-bold ${current ? "bg-marker text-on-marker" : "bg-sunk"}`}>{initial(profile.name)}</span>
                  <span className="line-clamp-2 min-w-0 font-semibold">{profile.name}</span>
                </button>
                <DeleteButton
                  iconOnly
                  label={t("profile.delete", { name: profile.name })}
                  title={t("profile.delete_title", { name: profile.name })}
                  body={t("profile.delete_body")}
                  onDelete={() => remove(profile)}
                  onDeleted={() => current && forgetProfile()}
                />
              </li>
            );
          })}
        </ul>
      )}
      <form
        className={`${card} space-y-3 p-4`}
        onSubmit={(event) => {
          event.preventDefault();
          if (name.trim() && !create.isPending) create.mutate(name.trim());
        }}
      >
        <h2 className="text-xl">{t("profile.new")}</h2>
        <Field label={t("profile.name")} error={create.isError ? (create.error instanceof ApiError && create.error.code === "conflict" ? t("error.name_taken") : i18n.error(create.error)) : undefined}>
          {(props) => <input {...props} className={field} value={name} maxLength={60} autoComplete="off" onChange={(e) => setName(e.target.value)} />}
        </Field>
        <button className={button.main} disabled={!name.trim() || create.isPending}>{t("profile.add")}</button>
      </form>
      <div className="mt-4 flex flex-wrap items-center gap-x-3">
        <button type="button" className={button.text} onClick={() => pick(null)}>{t("profile.guest")}</button>
        <span className="text-soft">{t("profile.guest_help")}</span>
      </div>
    </div>
  );
}
