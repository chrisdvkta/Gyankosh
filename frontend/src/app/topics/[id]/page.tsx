"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowLeft,
  Loader2,
  FileText,
  TrendingUp,
  TrendingDown,
  Minus,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { PaperCard, PaperCardSkeleton } from "@/components/search/PaperCard";
import { api, type Paper, type Topic } from "@/lib/api";

const PAGE_SIZE = 20;

function TopicTrendIcon({ trend }: { trend: Topic["trend"] }) {
  switch (trend) {
    case "up":
      return <TrendingUp className="h-4 w-4 text-green-500" />;
    case "down":
      return <TrendingDown className="h-4 w-4 text-red-500" />;
    default:
      return <Minus className="h-4 w-4 text-muted-foreground" />;
  }
}

export default function TopicDetailPage() {
  const params = useParams<{ id: string }>();
  const topicId = Array.isArray(params?.id) ? params.id[0] : params?.id;

  const [topic, setTopic] = useState<Topic | null>(null);
  const [papers, setPapers] = useState<Paper[]>([]);
  const [page, setPage] = useState(1);
  const [totalPapers, setTotalPapers] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPage(1);
  }, [topicId]);

  useEffect(() => {
    if (!topicId) {
      setError("Topic not found.");
      setIsLoading(false);
      return;
    }

    let isMounted = true;

    const loadTopic = async () => {
      setIsLoading(true);
      setError(null);

      try {
        const [topicResponse, papersResponse] = await Promise.all([
          api.getTopic(topicId),
          api.getTopicPapers(topicId, page, PAGE_SIZE),
        ]);

        const paperResults = await Promise.allSettled(
          papersResponse.paper_ids.map((paperId) => api.getPaper(paperId))
        );

        const loadedPapers = paperResults
          .filter((result): result is PromiseFulfilledResult<Paper> => result.status === "fulfilled")
          .map((result) => result.value);

        if (!isMounted) {
          return;
        }

        setTopic(topicResponse);
        setPapers(loadedPapers);
        setTotalPapers(papersResponse.total);
        setHasMore(papersResponse.has_more);
      } catch (err) {
        if (!isMounted) {
          return;
        }

        console.error("Error loading topic details:", err);
        setError("Failed to load topic papers. Please try again.");
        setPapers([]);
      } finally {
        if (isMounted) {
          setIsLoading(false);
        }
      }
    };

    loadTopic();

    return () => {
      isMounted = false;
    };
  }, [topicId, page]);

  const totalPages = Math.max(1, Math.ceil(totalPapers / PAGE_SIZE));

  return (
    <div className="container mx-auto px-4 py-8">
      <div className="mb-6">
        <Link href="/topics">
          <Button variant="ghost" className="px-0 hover:bg-transparent">
            <ArrowLeft className="h-4 w-4 mr-2" />
            Back to topics
          </Button>
        </Link>
      </div>

      {error ? (
        <Card className="border-destructive">
          <CardContent className="py-12 text-center">
            <p className="text-destructive">{error}</p>
          </CardContent>
        </Card>
      ) : (
        <>
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="mb-8"
          >
            <Card className="bg-gradient-to-r from-primary/5 to-secondary/5">
              <CardHeader className="pb-4">
                <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                  <div>
                    <CardTitle className="text-3xl mb-3">
                      {topic?.name || "Topic"}
                    </CardTitle>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="secondary" className="gap-1">
                        <FileText className="h-3 w-3" />
                        {totalPapers.toLocaleString()} papers
                      </Badge>
                      {topic && (
                        <Badge variant="outline" className="gap-1">
                          <TopicTrendIcon trend={topic.trend} />
                          {topic.trend === "up"
                            ? "Trending up"
                            : topic.trend === "down"
                            ? "Declining"
                            : "Stable"}
                        </Badge>
                      )}
                      <Badge variant="outline">
                        Page {page} of {totalPages}
                      </Badge>
                    </div>
                  </div>
                </div>
              </CardHeader>
              {topic && (
                <CardContent className="pt-0">
                  <p className="text-muted-foreground mb-4">
                    Explore papers clustered under this topic. The list is
                    paginated so you can browse the full topic instead of only
                    the first 20 matches.
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {topic.keywords.map((keyword) => (
                      <Badge key={keyword} variant="outline">
                        {keyword}
                      </Badge>
                    ))}
                  </div>
                </CardContent>
              )}
            </Card>
          </motion.div>

          <Separator className="mb-8" />

          {isLoading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {[1, 2, 3, 4].map((i) => (
                <PaperCardSkeleton key={i} />
              ))}
            </div>
          ) : papers.length === 0 ? (
            <Card>
              <CardContent className="py-12 text-center">
                <FileText className="h-12 w-12 mx-auto mb-4 text-muted-foreground opacity-50" />
                <p className="text-muted-foreground">
                  No papers found for this page.
                </p>
              </CardContent>
            </Card>
          ) : (
            <>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8">
                {papers.map((paper) => (
                  <PaperCard key={paper.paper_id} paper={paper} />
                ))}
              </div>

              <div className="flex items-center justify-between gap-4">
                <p className="text-sm text-muted-foreground">
                  Showing {Math.min((page - 1) * PAGE_SIZE + 1, totalPapers)}-
                  {Math.min(page * PAGE_SIZE, totalPapers)} of{" "}
                  {totalPapers.toLocaleString()} papers
                </p>
                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setPage((current) => Math.max(1, current - 1))}
                    disabled={page === 1 || isLoading}
                  >
                    <ChevronLeft className="h-4 w-4 mr-1" />
                    Previous
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setPage((current) => current + 1)}
                    disabled={!hasMore || isLoading}
                  >
                    Next
                    <ChevronRight className="h-4 w-4 ml-1" />
                  </Button>
                </div>
              </div>
            </>
          )}
        </>
      )}

      {isLoading && (
        <div className="fixed bottom-6 right-6">
          <div className="flex items-center gap-2 rounded-full border bg-background px-4 py-2 shadow-lg">
            <Loader2 className="h-4 w-4 animate-spin text-primary" />
            <span className="text-sm text-muted-foreground">Loading papers</span>
          </div>
        </div>
      )}
    </div>
  );
}
