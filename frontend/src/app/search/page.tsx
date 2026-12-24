"use client";
import { useInfiniteQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { CollectionSelect, documentHref } from "@/components/Documents";
import { button, card, Empty, ErrorNote, Field, field, Loading, LoadMore, PageHead } from "@/components/ui";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { highlight } from "@/lib/text";

export default function SearchPage() {
  const { t } = useI18n();
  const params = useSearchParams();
  const query = (params.get("q") ?? "").trim().slice(0, 500);
  const collection = params.get("collection") ?? "";
  return (
    <>
      <PageHead title={t("search.title")} lead={t("search.lead")} />
      <SearchForm key={`${query}\n${collection}`} query={query} collection={collection} />
      {query && <Results key={`r${query}\n${collection}`} query={query} collection={collection} />}
    </>
  );
}

function SearchForm({ query, collection }: { query: string; collection: string }) {
  const { t } = useI18n();
  const router = useRouter();
  const [text, setText] = useState(query);
  const [where, setWhere] = useState(collection);
  const go = (nextWhere: string) => {
    const next = new URLSearchParams();
    if (text.trim()) next.set("q", text.trim());
    if (nextWhere) next.set("collection", nextWhere);
    router.push(`/search/?${next}`);
  };
  return (
    <form role="search" className="mb-8 grid items-end gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto]" onSubmit={(event) => { event.preventDefault(); if (text.trim()) go(where); }}>
      <Field label={t("search.label")}>
        {(props) => <input {...props} type="search" enterKeyHint="search" className={field} value={text} maxLength={500} onChange={(event) => setText(event.target.value)} />}
      </Field>
      <Field label={t("collection.where")}>
        {(props) => <CollectionSelect {...props} all value={where} onChange={(next) => { setWhere(next); if (query) go(next); }} />}
      </Field>
      <button className={button.main} disabled={!text.trim()}>{t("search.submit")}</button>
    </form>
  );
}

function Results({ query, collection }: { query: string; collection: string }) {
  const { t } = useI18n();
  const search = useInfiniteQuery({
    queryKey: ["search", query, collection],
    queryFn: ({ pageParam, signal }) => api.search(query, collection || null, pageParam, signal),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.has_more ? last.page + 1 : undefined),
  });
  const results = search.data?.pages.flatMap((page) => page.results);
  if (search.isPending) return <Loading />;
  if (!results) return <ErrorNote error={search.error} onRetry={() => search.refetch()} />;
  if (!results.length) return <Empty title={t("search.none")}>{t("search.none_help")}</Empty>;
  return (
    <section>
      <h2 className="mb-3 line-clamp-3 text-xl">{t("search.results", { q: query })}</h2>
      <ul className="mb-4 space-y-3">
        {results.map((hit, index) => (
          <li key={index} className={`${card} p-4`}>
            <h3 className="text-lg">
              <Link href={documentHref(hit.document_id)} className="line-clamp-3 underline-offset-4 hover:underline">{hit.title}</Link>
            </h3>
            {hit.page !== null && <p className="text-soft">{t("doc.page", { n: hit.page })}</p>}
            <p className="mt-1 whitespace-pre-line">
              {highlight(hit.snippet, query).map((part, i) => (part.hit ? <mark key={i} className="rounded-sm bg-marker text-on-marker">{part.text}</mark> : part.text))}
            </p>
          </li>
        ))}
      </ul>
      <LoadMore query={search} />
    </section>
  );
}
