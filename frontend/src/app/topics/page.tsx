"use client";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AdminGate } from "@/components/AdminGate";
import { CollectionSelect, DocumentCard } from "@/components/Documents";
import { button, card, Empty, ErrorNote, Field, Loading, LoadMore, PageHead } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { allDocuments, useCollections } from "@/lib/queries";

const href = (collection: string, topic?: string) => `/topics/?${new URLSearchParams({ collection, ...(topic && { topic }) })}`;

export default function TopicsPage() {
  const { t } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const collections = useCollections();
  const collection = params.get("collection") || collections.data?.[0]?.id || "";
  const topic = params.get("topic");
  return (
    <>
      <PageHead title={t("topics.title")} lead={t("topics.lead")} />
      {collections.isPending ? <Loading />
        : !collections.data ? <ErrorNote error={collections.error} onRetry={() => collections.refetch()} />
        : !collection ? <Empty title={t("topics.no_collections")} actions={<Link href="/" className={button.plain}>{t("error.page_home")}</Link>}>{t("library.empty_help")}</Empty>
        : (
          <>
            <div className="mb-6 max-w-sm">
              <Field label={t("collection.choose")}>{(props) => <CollectionSelect {...props} value={collection} onChange={(id) => router.push(href(id))} />}</Field>
            </div>
            {topic ? <TopicDocuments key={topic} collection={collection} topic={topic} /> : <TopicList key={collection} collection={collection} />}
          </>
        )}
    </>
  );
}

function TopicList({ collection }: { collection: string }) {
  const { t, tn } = useI18n();
  const client = useQueryClient();
  const topics = useQuery({ queryKey: ["topics", collection], queryFn: () => api.topics(collection) });
  const refresh = useMutation({
    mutationFn: () => api.refreshTopics(collection),
    onSuccess: (data) => {
      client.setQueryData(["topics", collection], data);
      client.removeQueries({ queryKey: ["topic-documents", collection] });
    },
  });
  if (topics.isPending) return <Loading />;
  if (!topics.data) return <ErrorNote error={topics.error} onRetry={() => topics.refetch()} />;
  const { topics: list, stale } = topics.data;
  return (
    <div className="space-y-5">
      {list.length === 0 ? <Empty title={t("topics.empty")}>{t("topics.empty_help")}</Empty> : (
        <ul className="grid gap-4 sm:grid-cols-2">
          {list.map((topic) => (
            <li key={topic.id}>
              <Link href={href(collection, topic.id)} className={`${card} block h-full p-4 hover:border-blue`}>
                <span className="block font-display text-xl leading-snug font-bold">{topic.name}</span>
                <span className="mt-1 block text-soft">{topic.keywords.join(", ")}</span>
                <span className="mt-2 block text-base text-soft">{tn("library.documents", topic.document_count)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <div className="space-y-3">
        {stale && <p>{t("topics.stale")}</p>}
        {refresh.isError && <ErrorNote error={refresh.error} />}
        <AdminGate>
          <button type="button" className={button.plain} disabled={refresh.isPending} onClick={() => refresh.mutate()}>{t(refresh.isPending ? "topics.refreshing" : "topics.refresh")}</button>
        </AdminGate>
      </div>
    </div>
  );
}

function TopicDocuments({ collection, topic }: { collection: string; topic: string }) {
  const { t } = useI18n();
  const name = useQuery({ queryKey: ["topics", collection], queryFn: () => api.topics(collection) }).data?.topics.find(({ id }) => id === topic)?.name;
  const documents = useInfiniteQuery({
    queryKey: ["topic-documents", collection, topic],
    queryFn: ({ pageParam }) => api.topicDocuments(collection, topic, pageParam),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.has_more ? last.page + 1 : undefined),
  });
  const items = allDocuments(documents.data);
  const gone = documents.error instanceof ApiError && ["not_found", "invalid_input"].includes(documents.error.code);
  return (
    <section>
      <Link href={href(collection)} className={button.text}><ArrowLeft aria-hidden className="size-5" />{t("topics.back")}</Link>
      {name && <h2 className="mb-3 text-2xl">{name}</h2>}
      {documents.isPending ? <Loading />
        : !items ? <ErrorNote error={documents.error} message={gone ? t("topics.gone") : undefined} onRetry={gone ? undefined : () => documents.refetch()} />
        : items.length === 0 ? <Empty title={t("collection.empty")} />
        : <><ul className="mb-4 space-y-3">{items.map((doc) => <DocumentCard key={doc.id} doc={doc} />)}</ul><LoadMore query={documents} /></>}
    </section>
  );
}
