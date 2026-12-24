"use client";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { api } from "./api";
import { useProfile } from "./profile";
import type { Doc, DocPage, Job } from "./types";

export const useConfig = () => useQuery({ queryKey: ["config"], queryFn: api.config, staleTime: Infinity });
export const useHealth = () =>
  useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: (query) => (query.state.data?.status === "ok" && !query.state.error ? 30_000 : 10_000), retry: false });
export const useProfiles = () => useQuery({ queryKey: ["profiles"], queryFn: api.profiles });
export const useCollections = () => useQuery({ queryKey: ["collections"], queryFn: api.collections });

/** All loaded pages as one list. Documents added meanwhile push others onto the next page, so repeats are dropped. */
export function allDocuments(data: { pages: DocPage[] } | undefined): Doc[] | undefined {
  return data && [...new Map(data.pages.flatMap((page) => page.documents).map((doc) => [doc.id, doc])).values()];
}

export const useDocuments = (collectionId: string) =>
  useInfiniteQuery({
    queryKey: ["documents", collectionId],
    queryFn: ({ pageParam }) => api.documents(collectionId, pageParam),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.has_more ? last.page + 1 : undefined),
  });

export function useSaved() {
  const id = useProfile()?.id;
  return useQuery({ queryKey: ["saved", id], queryFn: api.saved, enabled: Boolean(id) });
}

export const isActive = (job: Job) => job.status === "queued" || job.status === "running";

/** Jobs of one collection. Polls while one is active, and refreshes the lists when one finishes. */
export function useJobs(collectionId: string) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["jobs", collectionId],
    queryFn: () => api.jobs(collectionId),
    refetchInterval: (q) => (q.state.data?.some(isActive) ? 1000 : false),
  });
  const finished = query.data?.filter((job) => !isActive(job)).map((job) => job.id).join();
  const seen = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (finished === undefined || finished === seen.current) return;
    const first = seen.current === undefined;
    seen.current = finished;
    if (first) return;
    for (const key of ["documents", "document", "related", "collections", "topics", "topic-documents", "search"]) client.invalidateQueries({ queryKey: [key] });
  }, [client, finished]);
  return query;
}
