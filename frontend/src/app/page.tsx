"use client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AdminGate } from "@/components/AdminGate";
import { AskBox } from "@/components/AskBox";
import { useLanguageName } from "@/components/Documents";
import { button, Dialog, Empty, ErrorNote, Field, field, Loading, PageHead, Select } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { setPending } from "@/lib/pending";
import { useCollections, useConfig } from "@/lib/queries";
import type { Collection } from "@/lib/types";

export default function LibraryPage() {
  const { t } = useI18n();
  const router = useRouter();
  const collections = useCollections();
  const [creating, setCreating] = useState(false);
  const create = <button type="button" className={button.plain} onClick={() => setCreating(true)}><Plus aria-hidden className="size-5" />{t("library.new")}</button>;
  return (
    <>
      <PageHead title={t("library.title")} />
      <section className="exercise-page mb-10 rounded-xl border border-line">
        <AskBox big label={t("library.ask_title")} onAsk={(question) => { setPending(question); router.push("/ask/"); }} />
      </section>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl">{t("library.collections")}</h2>
        {collections.data && collections.data.length > 0 && create}
      </div>
      {collections.isPending ? <Loading />
        : !collections.data ? <ErrorNote error={collections.error} onRetry={() => collections.refetch()} />
        : collections.data.length === 0 ? <Empty title={t("library.empty")} actions={create}>{t("library.empty_help")}</Empty>
        : <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{collections.data.map((collection) => <Book key={collection.id} collection={collection} />)}</ul>}
      <Dialog open={creating} onClose={() => setCreating(false)} title={t("library.new")}>
        <AdminGate><CreateForm /></AdminGate>
      </Dialog>
    </>
  );
}

// A steady colour per collection, like covers on a shelf, helps small children find theirs again.
const COVERS = ["bg-blue", "bg-leaf", "bg-marker", "bg-rose"];
const cover = (id: string) => COVERS[[...id].reduce((sum, char) => sum + char.charCodeAt(0), 0) % COVERS.length];

function Book({ collection }: { collection: Collection }) {
  const { tn } = useI18n();
  const language = useLanguageName();
  return (
    <li>
      <Link href={`/collection/?id=${encodeURIComponent(collection.id)}`} className="flex h-full overflow-hidden rounded-xl border border-line bg-paper hover:border-blue">
        <span aria-hidden className={`w-4 shrink-0 ${cover(collection.id)}`} />
        <span className="min-w-0 flex-1 p-4">
          <span className="line-clamp-3 font-display text-xl leading-snug font-bold">{collection.name}</span>
          {collection.description && <span className="mt-1 line-clamp-2">{collection.description}</span>}
          <span className="mt-2 block text-base text-soft">
            {tn("library.documents", collection.document_count)}
            {collection.language && ` · ${language(collection.language)}`}
          </span>
        </span>
      </Link>
    </li>
  );
}

function CreateForm() {
  const i18n = useI18n();
  const { t } = i18n;
  const router = useRouter();
  const client = useQueryClient();
  const languageName = useLanguageName();
  const languages = useConfig().data?.languages ?? [];
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [language, setLanguage] = useState("");
  const create = useMutation({
    mutationFn: api.createCollection,
    onSuccess: async (collection) => {
      await client.invalidateQueries({ queryKey: ["collections"] });
      router.push(`/collection/?id=${encodeURIComponent(collection.id)}`);
    },
  });
  const taken = create.error instanceof ApiError && create.error.code === "conflict";
  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (name.trim() && !create.isPending) create.mutate({ name: name.trim(), description: description.trim(), ...(language && { language }) });
      }}
    >
      <Field label={t("collection.name")} hint={t("collection.name_hint")} error={taken ? t("error.name_taken") : undefined}>
        {(props) => <input {...props} className={field} value={name} maxLength={120} autoComplete="off" onChange={(e) => { create.reset(); setName(e.target.value); }} />}
      </Field>
      <Field label={t("collection.description")} optional>
        {(props) => <textarea {...props} className={field} rows={2} maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />}
      </Field>
      <Field label={t("collection.language")}>
        {(props) => (
          <Select {...props} value={language} onChange={(e) => setLanguage(e.target.value)}>
            <option value="">{t("collection.language_mixed")}</option>
            {languages.map(({ code }) => <option key={code} value={code}>{languageName(code)}</option>)}
          </Select>
        )}
      </Field>
      {create.isError && !taken && <ErrorNote error={create.error} />}
      <button className={button.main} disabled={!name.trim() || create.isPending}>{t("collection.create")}</button>
    </form>
  );
}
