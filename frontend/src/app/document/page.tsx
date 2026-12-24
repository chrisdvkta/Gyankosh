"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, MessageCircleQuestion } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { DocumentCard, SaveButton, useLanguageName } from "@/components/Documents";
import { Rich } from "@/components/Rich";
import { button, card, DeleteButton, ErrorNote, Field, Loading, PageHead, Select } from "@/components/ui";
import { Working } from "@/components/Working";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useCollections, useConfig } from "@/lib/queries";
import { safeUrl } from "@/lib/text";
import type { Doc } from "@/lib/types";

export default function DocumentPage() {
  const id = useSearchParams().get("id") ?? "";
  const doc = useQuery({ queryKey: ["document", id], queryFn: () => api.document(id), enabled: id !== "" });
  if (doc.data) return <DocumentView key={id} doc={doc.data} />;
  // A mistyped id is refused as invalid; to the reader that is the same as a missing document.
  const missing = !id || (doc.error instanceof ApiError && ["not_found", "invalid_input"].includes(doc.error.code));
  if (missing) return <ErrorNote error={new ApiError("not_found", "")} />;
  if (doc.isError) return <ErrorNote error={doc.error} onRetry={() => doc.refetch()} />;
  return <Loading />;
}

function DocumentView({ doc }: { doc: Doc }) {
  const { t, tn, date, server } = useI18n();
  const router = useRouter();
  const client = useQueryClient();
  const language = useLanguageName();
  const collection = useCollections().data?.find(({ id }) => id === doc.collection_id);
  const meta = doc.metadata ?? {};
  const url = safeUrl(meta.url);
  const collectionHref = `/collection/?id=${encodeURIComponent(doc.collection_id)}`;
  return (
    <div className="space-y-8">
      <PageHead title={doc.title} lang={doc.language ?? undefined}>
        <p className="mt-2 flex flex-wrap gap-x-4 text-soft">
          {collection && <Link href={collectionHref} className="text-blue underline underline-offset-4">{collection.name}</Link>}
          {meta.authors && meta.authors.length > 0 && <span>{t("doc.authors", { names: meta.authors.join(", ") })}</span>}
          {date(meta.published) && <span>{t("doc.published", { date: date(meta.published) })}</span>}
          {doc.language && <span>{language(doc.language)}</span>}
          {doc.page_count !== null && <span>{tn("doc.pages", doc.page_count)}</span>}
          {meta.categories?.map((category) => <span key={category}>{category}</span>)}
        </p>
        {doc.filename && doc.filename.replace(/\.\w+$/, "") !== doc.title && <p className="text-soft">{doc.filename}</p>}
        {url && (
          <a href={url} target="_blank" rel="noreferrer" className={button.text}>
            <ExternalLink aria-hidden className="size-4" />{t("doc.original")} ({t("doc.original_help")})
          </a>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Link href={`/ask/?document=${encodeURIComponent(doc.id)}`} className={button.main}><MessageCircleQuestion aria-hidden className="size-5" />{t("doc.ask")}</Link>
          <SaveButton doc={doc} />
        </div>
      </PageHead>
      {doc.warnings.length > 0 && (
        <section className="rounded-xl bg-amber-wash p-4">
          <h2 className="text-lg">{t("doc.warnings")}</h2>
          <ul className="list-disc pl-5">{doc.warnings.map((warning) => <li key={warning} lang={server(warning).lang}>{server(warning).text}</li>)}</ul>
        </section>
      )}
      <SummaryPanel doc={doc} />
      {doc.excerpt && (
        <section>
          <h2 className="mb-2 text-xl">{t("doc.excerpt")}</h2>
          <p lang={doc.language ?? undefined} className="max-w-prose whitespace-pre-line">{doc.excerpt}</p>
        </section>
      )}
      <Related id={doc.id} />
      <DeleteButton
        admin
        label={t("doc.delete")}
        title={t("doc.delete_title", { name: doc.title })}
        body={t("doc.delete_body")}
        onDelete={() => api.deleteDocument(doc.id)}
        onDeleted={() => {
          router.push(collectionHref);
          client.invalidateQueries({ predicate: (query) => !query.queryKey.includes(doc.id) });
        }}
      />
    </div>
  );
}

function SummaryPanel({ doc }: { doc: Doc }) {
  const { t, locale } = useI18n();
  const languages = useConfig().data?.languages ?? [];
  const languageName = useLanguageName();
  const [picked, setPicked] = useState<string | null>(null);
  const language = picked ?? (languages.some(({ code }) => code === locale) ? locale : (languages[0]?.code ?? locale));
  const make = useMutation({ mutationFn: ({ language, refresh }: { language: string; refresh: boolean }) => api.summary(doc.id, language, refresh) });
  const summary = make.data;
  return (
    <section className={`${card} space-y-4 p-5`}>
      <div>
        <h2 className="text-xl">{t("summary.title")}</h2>
        <p className="max-w-prose text-soft">{t("summary.help")}</p>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        {languages.length > 1 && (
          <Field label={t("summary.language")}>
            {(props) => (
              <Select {...props} value={language} disabled={make.isPending} onChange={(event) => setPicked(event.target.value)}>
                {languages.map(({ code }) => <option key={code} value={code}>{languageName(code)}</option>)}
              </Select>
            )}
          </Field>
        )}
        <button type="button" className={button.main} disabled={make.isPending} onClick={() => make.mutate({ language, refresh: summary?.language === language })}>
          {t(summary?.language === language ? "summary.again" : "summary.make")}
        </button>
      </div>
      {make.isPending && <Working label={t("summary.working")}>{t("summary.slow")}</Working>}
      {make.isError && <ErrorNote error={make.error} />}
      {summary && (
        <>
          <Rich text={summary.summary} lang={summary.language} />
          {summary.partial && <p className="text-soft">{t("summary.partial")}</p>}
        </>
      )}
    </section>
  );
}

function Related({ id }: { id: string }) {
  const { t } = useI18n();
  const related = useQuery({ queryKey: ["related", id], queryFn: () => api.related(id) });
  return (
    <section>
      <h2 className="mb-3 text-xl">{t("doc.related")}</h2>
      {related.isPending ? <Loading />
        : !related.data ? <ErrorNote error={related.error} onRetry={() => related.refetch()} />
        : related.data.length === 0 ? <p className="text-soft">{t("doc.related_empty")}</p>
        : <ul className="space-y-3">{related.data.map((doc) => <DocumentCard key={doc.id} doc={doc} />)}</ul>}
    </section>
  );
}
