"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  Bookmark,
  Calendar,
  Trash2,
  ExternalLink,
  Loader2,
  FolderOpen,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/contexts/AuthContext";
import { api, type SavedPaper } from "@/lib/api";
import { toast } from "sonner";

export default function SavedPapersPage() {
  const router = useRouter();
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const [savedPapers, setSavedPapers] = useState<SavedPaper[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [removingId, setRemovingId] = useState<string | null>(null);

  useEffect(() => {
    // Redirect to home if not authenticated
    if (!authLoading && !isAuthenticated) {
      router.push("/");
      return;
    }

    const fetchSavedPapers = async () => {
      if (!isAuthenticated) return;

      try {
        const papers = await api.getSavedPapers();
        setSavedPapers(papers);
      } catch (error) {
        console.error("Error fetching saved papers:", error);
        toast.error("Failed to load saved papers");
      } finally {
        setIsLoading(false);
      }
    };

    if (isAuthenticated) {
      fetchSavedPapers();
    }
  }, [isAuthenticated, authLoading, router]);

  const handleRemove = async (paperId: string) => {
    setRemovingId(paperId);

    try {
      await api.unsavePaper(paperId);
      setSavedPapers((prev) => prev.filter((p) => p.paper_id !== paperId));
      toast.success("Paper removed from saved list");
    } catch (error) {
      toast.error("Failed to remove paper");
    } finally {
      setRemovingId(null);
    }
  };

  const formatDate = (dateStr?: string | null) => {
    if (!dateStr) return "N/A";
    try {
      return new Date(dateStr).toLocaleDateString("en-US", {
        year: "numeric",
        month: "short",
        day: "numeric",
      });
    } catch {
      return "N/A";
    }
  };

  // Show loading while checking auth
  if (authLoading || (!isAuthenticated && isLoading)) {
    return (
      <div className="container mx-auto px-4 py-8 pt-24">
        <div className="space-y-6">
          <Skeleton className="h-10 w-64" />
          <div className="grid gap-4">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-40 w-full" />
            ))}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto px-4 py-8 pt-24">
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
      >
        {/* Header */}
        <div className="flex items-center gap-3 mb-8">
          <Bookmark className="h-8 w-8 text-primary" />
          <div>
            <h1 className="text-3xl font-bold">Saved Papers</h1>
            <p className="text-muted-foreground">
              {savedPapers.length} paper{savedPapers.length !== 1 ? "s" : ""} in
              your reading list
            </p>
          </div>
        </div>

        {/* Content */}
        {isLoading ? (
          <div className="grid gap-4">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-40 w-full" />
            ))}
          </div>
        ) : savedPapers.length === 0 ? (
          <Card className="text-center py-12">
            <CardContent>
              <FolderOpen className="h-16 w-16 mx-auto text-muted-foreground mb-4" />
              <h2 className="text-xl font-semibold mb-2">No saved papers yet</h2>
              <p className="text-muted-foreground mb-6">
                Start exploring and save papers you want to read later.
              </p>
              <Link href="/">
                <Button>
                  Explore Papers
                </Button>
              </Link>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4">
            {savedPapers.map((paper, index) => (
              <motion.div
                key={paper.paper_id}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: index * 0.05 }}
              >
                <Card className="hover:border-primary/50 transition-colors">
                  <CardHeader className="pb-2">
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex-1 min-w-0">
                        <Link
                          href={`/paper/${paper.paper_id}`}
                          className="hover:text-primary transition-colors"
                        >
                          <CardTitle className="text-lg line-clamp-2">
                            {paper.title}
                          </CardTitle>
                        </Link>
                        <div className="flex flex-wrap items-center gap-3 mt-2 text-sm text-muted-foreground">
                          {paper.primary_category && (
                            <Badge variant="secondary">
                              {paper.primary_category}
                            </Badge>
                          )}
                          <span className="flex items-center gap-1">
                            <Calendar className="h-3 w-3" />
                            {formatDate(paper.published)}
                          </span>
                          <span className="text-xs">
                            Saved {formatDate(paper.saved_at)}
                          </span>
                        </div>
                      </div>
                      <div className="flex items-center gap-2 flex-shrink-0">
                        <Button
                          variant="outline"
                          size="sm"
                          asChild
                        >
                          <Link href={`/paper/${paper.paper_id}`}>
                            <ExternalLink className="h-4 w-4 mr-1" />
                            View
                          </Link>
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleRemove(paper.paper_id)}
                          disabled={removingId === paper.paper_id}
                          className="text-muted-foreground hover:text-red-500"
                        >
                          {removingId === paper.paper_id ? (
                            <Loader2 className="h-4 w-4 animate-spin" />
                          ) : (
                            <Trash2 className="h-4 w-4" />
                          )}
                        </Button>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent>
                    <p className="text-sm text-muted-foreground line-clamp-2">
                      {paper.abstract}
                    </p>
                  </CardContent>
                </Card>
              </motion.div>
            ))}
          </div>
        )}
      </motion.div>
    </div>
  );
}
