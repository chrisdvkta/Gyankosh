"use client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Star } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useProfile } from "@/lib/profile";
import { useCollections, useConfig, useSaved } from "@/lib/queries";
import type { Doc } from "@/lib/types";
import PulseHeart from "./react-bits/PulseHeart";
import { card, Select } from "./ui";

export const documentHref = (id: string) => `/document/?id=${encodeURIComponent(id)}`;

/** Name of a document language in the reader's language, or as the server gives it. */
export function useLanguageName() {
  const { maybe } = useI18n();
  const languages = useConfig().data?.languages;
  return (code: string) => maybe(`language.${code}`, languages?.find((language) => language.code === code)?.name ?? code);
}

export function SaveButton({ doc }: { doc: Doc }) {
  const { t } = useI18n();
  const profile = useProfile();
  const client = useQueryClient();
  const saved = useSaved();
  const change = useMutation({
    mutationFn: (next: boolean) => (next ? api.save(doc.id) : api.unsave(doc.id)),
    onSettled: () => client.invalidateQueries({ queryKey: ["saved"] }),
  });
  if (!profile || !saved.data) return null;
  return (
    <span title={t("save.save")}>
      <PulseHeart
        liked={change.isPending ? change.variables : saved.data.some((other) => other.id === doc.id)}
        onChange={(next) => change.mutate(next)}
        disabled={change.isPending}
        label={`${t("save.save")}: ${doc.title}`}
        icon={<Star />}
        showCount={false}
        size={22}
        corner={8}
        likedColor="light-dark(#c98500, #f0be3c)"
        idleColor="var(--soft)"
        pillColor="var(--paper)"
        textColor="var(--ink)"
        className="min-h-11 min-w-11 disabled:opacity-100!"
      />
    </span>
  );
}

export function DocumentCard({ doc }: { doc: Doc }) {
  const { t, tn } = useI18n();
  const language = useLanguageName();
  const authors = doc.metadata?.authors ?? [];
  return (
    <li className={`${card} flex gap-2 p-4`}>
      <div className="min-w-0 flex-1">
        <h3 className="text-lg" lang={doc.language ?? undefined}>
          <Link href={documentHref(doc.id)} className="line-clamp-3 underline-offset-4 hover:underline">{doc.title}</Link>
        </h3>
        <p className="flex flex-wrap gap-x-3 text-base text-soft">
          {authors.length > 0 && <span className="line-clamp-1">{t("doc.authors", { names: authors.join(", ") })}</span>}
          {doc.language && <span>{language(doc.language)}</span>}
          {doc.page_count !== null && <span>{tn("doc.pages", doc.page_count)}</span>}
          {doc.warnings.length > 0 && <span className="font-semibold text-rose">{t("doc.warnings")}</span>}
        </p>
        <p className="mt-1 line-clamp-2" lang={doc.language ?? undefined}>{doc.excerpt}</p>
      </div>
      <SaveButton doc={doc} />
    </li>
  );
}

export function CollectionSelect({ value, onChange, all = false, ...rest }: { value: string; onChange: (id: string) => void; all?: boolean; id?: string }) {
  const { t } = useI18n();
  const collections = useCollections().data ?? [];
  const missing = value !== "" && !collections.some((collection) => collection.id === value);
  return (
    <Select {...rest} value={value} onChange={(event) => onChange(event.target.value)}>
      {all && <option value="">{t("collection.all")}</option>}
      {missing && <option value={value}>…</option>}
      {collections.map((collection) => <option key={collection.id} value={collection.id}>{collection.name}</option>)}
    </Select>
  );
}

export function NeedsProfile({ help }: { help: string }) {
  const { t } = useI18n();
  return (
    <div className="rounded-xl border-2 border-dashed border-line px-5 py-8">
      <h2 className="text-xl">{t("profile.needed")}</h2>
      <p className="mt-1 text-soft">{help}</p>
      <Link href="/profiles/" className="mt-2 inline-flex min-h-11 items-center font-semibold text-blue underline underline-offset-4">{t("profile.pick")}</Link>
    </div>
  );
}
