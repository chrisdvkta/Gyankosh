"use client";
import { useQueryClient } from "@tanstack/react-query";
import { MessageCircleQuestion, Search, Shapes } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AddMaterial } from "@/components/AddMaterial";
import { DocumentCard } from "@/components/Documents";
import { JobList } from "@/components/JobList";
import { button, DeleteButton, Empty, ErrorNote, Loading, LoadMore, PageHead } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { allDocuments, useCollections, useDocuments } from "@/lib/queries";
import type { Collection } from "@/lib/types";

export default function CollectionPage() {
  const id = useSearchParams().get("id") ?? "";
  const collections = useCollections();
  const collection = collections.data?.find((candidate) => candidate.id === id);
  if (collection) return <CollectionView key={id} collection={collection} />;
  if (collections.isPending || collections.isFetching) return <Loading />;
  return <ErrorNote error={collections.data ? new ApiError("not_found", "") : collections.error} onRetry={collections.data ? undefined : () => collections.refetch()} />;
}

function CollectionView({ collection }: { collection: Collection }) {
  const { t, tn } = useI18n();
  const router = useRouter();
  const client = useQueryClient();
  const documents = useDocuments(collection.id);
  const items = allDocuments(documents.data);
  const query = `?collection=${encodeURIComponent(collection.id)}`;
  return (
    <div className="space-y-8">
      <PageHead title={collection.name} lead={collection.description ?? undefined}>
        <div className="mt-4 flex flex-wrap gap-2">
          <Link href={`/ask/${query}`} className={button.main}><MessageCircleQuestion aria-hidden className="size-5" />{t("collection.ask")}</Link>
          <Link href={`/search/${query}`} className={button.plain}><Search aria-hidden className="size-5" />{t("collection.search")}</Link>
          <Link href={`/topics/${query}`} className={button.plain}><Shapes aria-hidden className="size-5" />{t("collection.topics")}</Link>
        </div>
      </PageHead>
      <AddMaterial collectionId={collection.id} />
      <JobList collectionId={collection.id} />
      <section>
        <h2 className="mb-3 text-xl">
          {t("collection.documents")}
          {documents.data && documents.data.pages[0].total > 0 && <span className="font-sans text-base font-normal text-soft"> · {tn("library.documents", documents.data.pages[0].total)}</span>}
        </h2>
        {documents.isPending ? <Loading />
          : !items ? <ErrorNote error={documents.error} onRetry={() => documents.refetch()} />
          : items.length === 0 ? <Empty title={t("collection.empty")}>{t("collection.empty_help")}</Empty>
          : <><ul className="mb-4 space-y-3">{items.map((doc) => <DocumentCard key={doc.id} doc={doc} />)}</ul><LoadMore query={documents} /></>}
      </section>
      <DeleteButton
        admin
        label={t("collection.delete")}
        title={t("collection.delete_title", { name: collection.name })}
        body={t("collection.delete_body")}
        onDelete={() => api.deleteCollection(collection.id)}
        onDeleted={() => {
          router.push("/");
          client.invalidateQueries({ predicate: (query) => !query.queryKey.includes(collection.id) });
        }}
      />
    </div>
  );
}
